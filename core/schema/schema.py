from dataclasses import dataclass

from pydantic import BaseModel, Field, HttpUrl, IPvAnyAddress, IPvAnyNetwork, EmailStr, AwareDatetime, model_validator, \
    field_validator
from typing import Literal, List, Optional, Union, Any, Dict, Annotated, TypedDict
from datetime import time, datetime, timezone
import socket
import uuid
import ipaddress

# --- 1. Define the Standardized Operations ---
PentestOperation = Literal[
    "active_scanning",  # Nmap, mass scan, aggressive probing
    "vulnerability_scanning",  # Nessus, Nuclei, automated CVE checks
    "exploitation",  # Firing exploits, popping shells
    "brute_force",  # Password guessing, credential stuffing
    "denial_of_service",  # DoS, stress testing (usually forbidden)
    "data_exfiltration",  # Stealing databases or files
    "lateral_movement"  # Pivoting from this machine to others
]


# ---------------------------------------------------------
# 1. Base Context & Configuration Models
# ---------------------------------------------------------

class NetworkContext(BaseModel):
    """Holds transport-layer and service information for a target."""
    port: Optional[int] = Field(None, ge=1, le=65535, description="Port number from 1 to 65535")
    service: Optional[str] = Field(None, description="The application service name (e.g., http, ssh, ntp, smb).")
    transport: Optional[Literal["tcp", "udp"]] = Field(default="tcp", description="The transport layer protocol.")
    network: Optional[Literal["ip", "icmp", "arp"]] = Field(default="ip", description="The network layer protocol.")

    @model_validator(mode='after')
    def auto_fill_port_and_service(self) -> 'NetworkContext':
        # Default to TCP if no transport is provided, as it's required for the socket lookup
        transport = self.transport

        # Scenario 1: We have a port, but no service
        if self.port and not self.service:
            try:
                # Use str() to ensure it doesn't pass None
                if transport:
                    self.service = socket.getservbyport(self.port, str(transport))
            except OSError:
                pass  # The port isn't in the standard OS list (e.g., 31337)

        # Scenario 2: We have a service, but no port
        elif self.service and not self.port:
            try:
                if transport:
                    self.port = socket.getservbyname(self.service.lower(), str(transport))
            except OSError:
                pass  # The service isn't recognized (e.g., custom_api)

        return self


class HttpContext(BaseModel):
    """Holds specific data for web endpoints, such as routes and HTTP methods."""
    resource: str = Field(
        description="The specific path or URI route, e.g., /v1/api/users. Do not include the domain here."
    )
    method: Optional[
        Literal["GET", "POST", "PUT", "DELETE", "ANY", "PATCH", "HEAD", "OPTIONS", "TRACE", "CONNECT"]] = Field(
        default="ANY",
        description="The HTTP method ONLY if the user explicitly mentions it. If not mentioned, leave it out or set to null."
    )
    requires_auth: Optional[bool] = Field(
        default=None,
        description="Set to True if the endpoint returns 401/403 or explicitly requires an authentication token."
    )
    content_type: Optional[Literal["json", "form", "xml", "multipart", "text", "unknown"]] = Field(
        default="unknown",
        description="The format of the payload expected in the request body (important for POST/PUT/PATCH)."
    )
    headers: Optional[Dict[str, str]] = Field(
        default_factory=dict,
        description="Specific custom headers required or observed on this endpoint (e.g., {'X-API-Version': '2.0'})."
    )
    parameters: Optional[List[str]] = Field(
        default_factory=list,
        description="A list of known query string or body parameters (e.g., ['id', 'username', 'q']). Crucial for fuzzing."
    )


class SoftwareComponent(BaseModel):
    """A strictly structured software or OS component representing the tech stack."""
    name: str = Field(
        description="The core name of the technology (e.g., 'windows', 'ubuntu', 'postgres', 'nginx'). Force to lowercase."
    )
    version: Optional[str] = Field(
        default=None,
        description="The exact version number, edition, or release if explicitly mentioned (e.g., '10', '22.04', 'Server 2019'). Do NOT guess if not stated."
    )
    vendor: Optional[str] = Field(
        default=None,
        description="The manufacturer or creator (e.g., 'microsoft', 'apache', 'canonical'). Useful for default credential guessing."
    )


class TechnicalContext(BaseModel):
    """Structured environmental metadata outlining the technologies in use."""
    os: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="Operating systems and their specific versions mentioned."
    )
    cloud_provider: Optional[List[str]] = Field(
        default_factory=list,
        description="Cloud environments (e.g., 'aws', 'azure', 'gcp')."
    )
    infrastructure: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="Containerization, orchestration, or hypervisors (e.g., 'docker', 'kubernetes', 'vmware')."
    )
    web_server: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="Web servers, load balancers, or reverse proxies (e.g., 'nginx', 'apache', 'iis', 'haproxy')."
    )
    identity_and_auth: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="IAM, SSO, or Directory services (e.g., 'active directory', 'keycloak', 'auth0', 'okta')."
    )
    ci_cd: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="DevOps pipelines and source control (e.g., 'jenkins', 'gitlab', 'github actions')."
    )
    framework: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="Application frameworks (e.g., 'react', 'fastapi', 'django', 'spring')."
    )
    language: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="Programming languages (e.g., 'python', 'java', 'php', 'go')."
    )
    waf_or_security: Optional[List[SoftwareComponent]] = Field(
        default_factory=list,
        description="Firewalls, WAFs, or EDRs mentioned (e.g., 'cloudflare', 'crowdstrike', 'f5')."
    )


class ToolPreferences(BaseModel):
    """Explicit instructions on which security tools to use or avoid during the engagement."""
    include: List[str] = Field(
        default_factory=list,
        description="Tools the user explicitly requested (e.g., 'nmap', 'ffuf', 'nuclei')."
    )
    exclude: List[str] = Field(
        default_factory=list,
        description="Tools the user explicitly forbids (e.g., 'sqlmap', 'metasploit')."
    )

    @field_validator('include', 'exclude')
    @classmethod
    def sanitize_tools(cls, v: List[str]) -> List[str]:
        """Sanitize tool names to lowercase and strip whitespace for exact matching."""
        cleaned_tools = [tool.strip().lower() for tool in v if isinstance(tool, str)]
        return cleaned_tools

    @model_validator(mode='after')
    def resolve_conflicts(self) -> 'ToolPreferences':
        """Ensure that if a tool is in both lists, 'exclude' always wins."""
        # Find overlapping tools
        overlap = set(self.include).intersection(set(self.exclude))

        if overlap:
            # Remove the conflicting tools from the 'include' list
            self.include = [tool for tool in self.include if tool not in overlap]

        return self


class RiskContext(BaseModel):
    """Defines the risk appetite and environment classification for the assessment."""
    environment_tier: Literal["production", "staging", "development", "lab"] = Field(
        default="production",
        description="The deployment environment of the target. Defaults to 'production' for maximum safety assumption."
    )
    destructive_actions_allowed: bool = Field(
        default=False,
        description="A hard safety override. True ONLY if the user explicitly says it's okay to drop databases, alter data, or cause Denial of Service (DoS)."
    )
    forbidden_operations: List[PentestOperation] = Field(
        default_factory=list,
        description="Specific attack types or operations that are strictly off-limits for this target."
    )
    allow_lateral_movement: bool = Field(
        default=False,
        description="If True, the AI is permitted to use compromised systems to pivot and attack other internal targets. Defaults to False."
    )
    exfiltration_limit: Literal["none", "proof_of_concept", "unrestricted"] = Field(
        default="proof_of_concept",
        description="Limits how much data the AI can extract upon successful exploitation. 'proof_of_concept' restricts extraction to 3-5 records."
    )


class ReportingRequirements(BaseModel):
    """Specifies how the findings should be reported and to whom."""
    audience: Literal["executive", "developer", "security_engineer", "auditor"] = Field(
        default="security_engineer",
        description="Who the final report is for. Executives need high-level risk; developers need code snippets."
    )
    compliance_frameworks: List[Literal["owasp_top_10", "pci_dss", "hipaa", "soc2", "gdpr"]] = Field(
        default_factory=list,
        description="Specific compliance standards the user wants the findings mapped to."
    )
    format: Literal["json", "markdown", "pdf", "html", "sarif"] = Field(
        default="markdown",
        description="The physical output format of the report. 'json' or 'sarif' are used for CI/CD and ticket integration."
    )
    minimum_severity: Literal["info", "low", "medium", "high", "critical"] = Field(
        default="info",
        description="The severity threshold for reporting. If set to 'high', the AI will quietly drop any low/medium findings from the final output."
    )
    evidence_level: Literal["summary", "reproduction_steps", "full_raw_output"] = Field(
        default="reproduction_steps",
        description="How much proof to include. 'summary' is brief, 'reproduction_steps' includes payloads, 'full_raw_output' includes raw tool dumps."
    )
    ticket_integration: bool = Field(
        default=False,
        description="If True, formats the output specifically so it can be ingested by issue trackers like Jira or GitLab Issues."
    )


class TimeConstraints(BaseModel):
    """
    Model for time-related constraints on pentest execution.
    Defines duration limits, deadlines, and allowed execution windows.
    """
    duration_minutes: Optional[int] = Field(
        default=None,
        ge=1,
        description=(
            "Maximum allowed runtime converted into total MINUTES. "
            "For example, '2 hours' = 120. '1 day' = 1440. "
            "Do NOT infer if not explicitly provided."
        )
    )
    deadline: Optional[AwareDatetime] = Field(
        default=None,
        description=(
            "Absolute stop time. MUST be an ISO 8601 timezone-aware datetime "
            "(e.g., '2026-12-31T23:59:59Z' or '2026-12-31T23:59:59+02:00'). "
            "Do NOT guess if not specified."
        )
    )
    local_timezone: Optional[str] = Field(
        default="UTC",
        description="The timezone explicitly mentioned by the user (e.g., 'EST', 'America/New_York'). Defaults to 'UTC' if unstated."
    )
    schedule_start: Optional[time] = Field(
        default=None,
        description="Start of the allowed daily execution window in 24h format (HH:MM:SS)."
    )
    schedule_end: Optional[time] = Field(
        default=None,
        description="End of the allowed daily execution window in 24h format (HH:MM:SS)."
    )
    allowed_days: Optional[
        List[Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]]] = Field(
        default=None,
        description="Specific days of the week the assessment is allowed to run. If None, all days are permitted."
    )

    @model_validator(mode='after')
    def validate_schedule_logic(self) -> 'TimeConstraints':
        """Ensure that if a schedule window is provided, both start and end exist."""
        if bool(self.schedule_start) != bool(self.schedule_end):
            raise ValueError(
                "Invalid schedule: If a daily window is defined, BOTH schedule_start and schedule_end must be provided.")
        return self

    @field_validator('deadline')
    @classmethod
    def ensure_future_deadline(cls, v: Optional[AwareDatetime]) -> Optional[AwareDatetime]:
        """Validate that the given deadline is in the future."""
        if v is not None:
            now_utc = datetime.now(timezone.utc)
            llm_time_utc = v.astimezone(timezone.utc)
            if llm_time_utc <= now_utc:
                raise ValueError(
                    f"The generated deadline ({v}) is in the past! "
                    f"The current system time is {now_utc.isoformat()}. "
                    "You must generate a deadline in the future."
                )
        return v


class Objective(BaseModel):
    """A strictly constrained pentesting goal mapped to the MITRE ATT&CK / Kill Chain."""
    category: Literal[
        "osint", "reconnaissance", "vulnerability_discovery", "initial_access",
        "execution", "privilege_escalation", "defense_evasion", "credential_access",
        "lateral_movement", "collection", "exfiltration", "impact", "custom"
    ] = Field(description="The phase of the MITRE ATT&CK / Kill Chain this objective belongs to.")

    description: Annotated[str, Field(max_length=80)] = Field(
        description="A highly concise, imperative command (e.g., 'Discover open ports', 'Find CVEs in FastAPI'). Max 80 characters."
    )
    success_criteria: str = Field(
        description="The explicit condition that must be met for the AI to mark this objective as 'complete' (e.g., 'Nmap scan covers all 65535 ports')."
    )
    status: Literal["pending", "in_progress", "completed", "failed", "blocked"] = Field(
        default="pending",
        description="The current status of the objective. 'pending' means the AI has not yet started scanning."
    )
    priority: Literal["low", "medium", "high", "critical"] = Field(
        default="medium",
        description="The relative priority of this objective. 'medium' is the default. Critical objectives will be attempted before others following the hierarchy."
    )
    tool_dependencies: Optional[List[str]] = Field(
        default_factory=list,
        description="Optional list of tools needed to achieve this objective."
    )


class RuleOfEngagement(BaseModel):
    """Defines the boundaries and high-level rules for the penetration test."""
    risk_context: RiskContext = Field(default_factory=RiskContext)
    reporting_requirements: ReportingRequirements = Field(default_factory=ReportingRequirements)
    time_constraints: Optional[TimeConstraints] = Field(default=None)


class TargetExecutionConfig(BaseModel):
    """The specific rules, intensity, and context applied ONLY to a specific target."""
    intensity: Annotated[
        Literal["paranoid", "sneaky", "polite", "balanced", "aggressive", "insane"],
        Field(default="balanced", description="Controls scan speed/noise for this specific target.")
    ]
    strategy: Annotated[
        Literal["surgical", "exhaustive", "evasive", "non-intrusive"],
        Field(default="exhaustive", description="The methodology applied to this target.")
    ]
    time_constraints: Optional[TimeConstraints] = Field(
        default=None,
        description="Allowed execution windows for this specific target."
    )
    technical_context: Optional[TechnicalContext] = Field(
        default=None,
        description="The specific tech stack running on this target."
    )
    #tool_preferences: Optional[ToolPreferences] = Field(
    #    default=None,
    #    description="Tools explicitly allowed or blocked for this target."
    #)
    risk_context: RiskContext = Field(
        default_factory=RiskContext,
        description="The safety override and environment tier for this target."
    )


# ---------------------------------------------------------
# 2. Base Target Model
# ---------------------------------------------------------

class BaseTarget(BaseModel):
    """Fields and execution rules shared across ALL targets."""
    target_id: str = Field(
        default_factory=lambda: f"target_{uuid.uuid4().hex[:8]}",
        frozen=True,
        description="A unique identifier for this target. Auto-generated and immutable."
    )
    is_excluded: bool = Field(default=False,
                              description="Set to True if the user explicitly wants to avoid/blacklist this target.")
    tags: List[str] = Field(default_factory=list, description="Contextual tags, e.g., ['production', 'internal']")
    auth_profile_id: Optional[str] = Field(None, description="ID of credentials to use, if mentioned.")
    network: Optional[NetworkContext] = None
    http_context: Optional[HttpContext] = None
    execution_config: TargetExecutionConfig = Field(
        default_factory=TargetExecutionConfig,
        description="The rules of engagement, context, and constraints specific to this target."
    )

    @model_validator(mode="before")
    @classmethod
    def prevent_provided_target_id(cls, data: Any) -> Any:
        """Strips the target_id if the LLM hallucinated one, forcing the default_factory to run."""
        if isinstance(data, dict) and "target_id" in data:
            data.pop("target_id")
        return data


# ---------------------------------------------------------
# 3. Specific Target Types (Strictly enforced)
# ---------------------------------------------------------

class IPAddressTarget(BaseTarget):
    """Target representing a single IPv4 or IPv6 address."""
    type: Literal["ip"] = "ip"
    value: IPvAnyAddress = Field(description="A valid IPv4 or IPv6 address.")


class IPRangeTarget(BaseTarget):
    """Target representing a range of IP addresses."""
    type: Literal["ip_range"] = "ip_range"
    start: IPvAnyAddress = Field(description="A valid IPv4 or IPv6 address.")
    end: IPvAnyAddress = Field(description="A valid IPv4 or IPv6 address.")

    @model_validator(mode='after')
    def validate_range(self) -> 'IPRangeTarget':
        # Convert to integers to easily compare them regardless of v4/v6
        if int(ipaddress.ip_address(self.start)) > int(ipaddress.ip_address(self.end)):
            raise ValueError(f"Start IP ({self.start}) must be logically lower than End IP ({self.end}).")
        return self


class IPCidrTarget(BaseTarget):
    """Target representing a network CIDR block."""
    type: Literal["cidr"] = "cidr"
    value: IPvAnyNetwork = Field(description="A valid IPv4 or IPv6 CIDR block, e.g., 192.168.1.0/24.")


class DomainTarget(BaseTarget):
    """Target representing a fully qualified domain name (FQDN)."""
    type: Literal["domain"] = "domain"
    value: str = Field(description="A fully qualified domain name. No http:// prefixes.")
    is_wildcard: bool = Field(default=False, description="Set to True if the domain starts with *.")

    @model_validator(mode="before")
    @classmethod
    def sweep_nulls_and_auto_calculate(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # 1. Sweep away the explicit null so it doesn't crash Pydantic
            if data.get("is_wildcard") is None:
                data.pop("is_wildcard", None)

            # 2. Auto-calculate the boolean regardless of what the LLM guessed!
            domain_val = data.get("value", "")
            if isinstance(domain_val, str):
                data["is_wildcard"] = domain_val.startswith("*")

        return data


class HostnameTarget(BaseTarget):
    """Target representing an internal hostname."""
    type: Literal["hostname"] = "hostname"
    value: str = Field(description="An internal hostname, e.g., db-server-01.")


class EndpointTarget(BaseTarget):
    """Target representing a specific HTTP/HTTPS URL endpoint."""
    type: Literal["endpoint"] = "endpoint"
    value: HttpUrl = Field(description="A full, valid URL including scheme (http/https).")


class EmailTarget(BaseTarget):
    """Target representing an email address for OSINT or phishing operations."""
    type: Literal["email"] = "email"
    value: EmailStr = Field(description="A valid email address for OSINT or phishing.")


class UsernameTarget(BaseTarget):
    """Target representing a username or handle."""
    type: Literal["username"] = "username"
    value: str = Field(description="A username or handle to hunt across platforms.")


class CloudProviderTarget(BaseTarget):
    """Target representing a cloud provider account or project."""
    type: Literal["cloud-provider"] = "cloud-provider"
    value: str = Field(description="The cloud provider name (e.g., 'aws', 'azure', 'gcp').")


class CloudTenantTarget(BaseTarget):
    """Target representing a cloud environment tenant or account."""
    type: Literal["cloud-tenant"] = "cloud-tenant"
    value: str = Field(description="The AWS Account ID, Azure Tenant ID, or GCP Project ID.")
    provider: Literal["aws", "azure", "gcp"] = Field(description="The cloud provider.")


class CloudStorageTarget(BaseTarget):
    """Target representing a cloud storage container or bucket."""
    type: Literal["cloud-storage"] = "cloud-storage"
    value: str = Field(description="The bucket or container name/URI (e.g., s3://company-backups).")
    provider: Literal["aws", "azure", "gcp"] = Field(description="The cloud provider.")


class WildCardTarget(BaseTarget):
    """Target representing the global wildcard"""
    type: Literal["wildcard"] = "wildcard"
    value: str = "*"


# ---------------------------------------------------------
# 4. Blacklist Target Models
# ---------------------------------------------------------
# We redefine these without inheriting from BaseTarget to make them 
# lighter and avoid unnecessary fields (like execution_config) for blacklists.

class BlacklistBase(BaseModel):
    """Base fields for blacklist items."""
    network: Optional[NetworkContext] = None
    http_context: Optional[HttpContext] = None


class IPAddressBlacklist(BlacklistBase):
    type: Literal["ip"] = "ip"
    value: IPvAnyAddress = Field(description="A valid IPv4 or IPv6 address.")


class IPRangeBlacklist(BlacklistBase):
    type: Literal["ip_range"] = "ip_range"
    start: IPvAnyAddress = Field(description="A valid IPv4 or IPv6 address.")
    end: IPvAnyAddress = Field(description="A valid IPv4 or IPv6 address.")

    @model_validator(mode='after')
    def validate_range(self) -> 'IPRangeBlacklist':
        if int(ipaddress.ip_address(self.start)) > int(ipaddress.ip_address(self.end)):
            raise ValueError(f"Start IP ({self.start}) must be logically lower than End IP ({self.end}).")
        return self


class IPCidrBlacklist(BlacklistBase):
    type: Literal["cidr"] = "cidr"
    value: IPvAnyNetwork = Field(description="A valid IPv4 or IPv6 CIDR block.")


class DomainBlacklist(BlacklistBase):
    type: Literal["domain"] = "domain"
    value: str = Field(description="A fully qualified domain name.")
    is_wildcard: bool = Field(default=False, description="Set to True if the domain starts with *.")

    @model_validator(mode="before")
    @classmethod
    def sweep_nulls_and_auto_calculate(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # 1. Sweep away the explicit null so it doesn't crash Pydantic
            if data.get("is_wildcard") is None:
                data.pop("is_wildcard", None)

            # 2. Auto-calculate the boolean regardless of what the LLM guessed!
            domain_val = data.get("value", "")
            if isinstance(domain_val, str):
                data["is_wildcard"] = domain_val.startswith("*")

        return data


class HostnameBlacklist(BlacklistBase):
    type: Literal["hostname"] = "hostname"
    value: str = Field(description="An internal hostname.")


class EndpointBlacklist(BlacklistBase):
    type: Literal["endpoint"] = "endpoint"
    value: HttpUrl = Field(description="A full, valid URL including scheme.")


class EmailBlacklist(BlacklistBase):
    type: Literal["email"] = "email"
    value: EmailStr = Field(description="A valid email address.")


class UsernameBlacklist(BlacklistBase):
    type: Literal["username"] = "username"
    value: str = Field(description="A username or handle.")


class CloudProviderBlacklist(BlacklistBase):
    type: Literal["cloud-provider"] = "cloud-provider"
    value: str = Field(description="The cloud provider name.")


class CloudTenantBlacklist(BlacklistBase):
    type: Literal["cloud-tenant"] = "cloud-tenant"
    value: str = Field(description="The AWS Account ID, Azure Tenant ID, or GCP Project ID.")
    provider: Literal["aws", "azure", "gcp"] = Field(description="The cloud provider.")


class CloudStorageBlacklist(BlacklistBase):
    type: Literal["cloud-storage"] = "cloud-storage"
    value: str = Field(description="The bucket or container name/URI.")
    provider: Literal["aws", "azure", "gcp"] = Field(description="The cloud provider.")


class WildCardBlacklist(BlacklistBase):
    type: Literal["wildcard"] = "wildcard"
    value: str = "*"


# ---------------------------------------------------------
# 5. The Discriminated Unions (The Engine)
# ---------------------------------------------------------

TargetItem = Annotated[
    Union[
        IPAddressTarget, IPRangeTarget, IPCidrTarget, DomainTarget, HostnameTarget,
        EndpointTarget, EmailTarget, UsernameTarget, CloudProviderTarget,
        CloudTenantTarget, CloudStorageTarget, WildCardTarget,
    ],
    Field(discriminator="type")
]

BlacklistItem = Annotated[
    Union[
        IPAddressBlacklist, IPRangeBlacklist, IPCidrBlacklist, DomainBlacklist, HostnameBlacklist,
        EndpointBlacklist, EmailBlacklist, UsernameBlacklist, CloudProviderBlacklist,
        CloudTenantBlacklist, CloudStorageBlacklist, WildCardBlacklist,
    ],
    Field(discriminator="type")
]


# ---------------------------------------------------------
# 6. The Final Output Schema for LangChain
# ---------------------------------------------------------

class PentestInputProfile(BaseModel):
    """
    Main schema for the penetration testing input profile.
    Defines all parameters needed to execute a pentest, including targets,
    objectives, intensity levels, and constraints.
    """
    targets: List[TargetItem] = Field(
        default_factory=list,
        description="The list of parsed targets, each containing its own specific execution rules."
    )
    global_objectives: List[Objective] = Field(
        default_factory=list,
        description="The overarching goals of the pentest engagement."
    )
    global_reporting: ReportingRequirements = Field(
        default_factory=ReportingRequirements,
        description="Who the final report is for and what compliance frameworks are needed."
    )
    global_time_constraints: Optional[TimeConstraints] = Field(
        default=None,
        description="Overarching time limits applied to the entire engagement, regardless of target."
    )
    rules_of_engagement: RuleOfEngagement = Field(
        default_factory=RuleOfEngagement,
        description="The overall rules of engagement, including risk context, time constraints, and tool preferences."
    )


class PentestScope(BaseModel):
    """

    Main schema for the penetration testing scope profile

    Defines all parameters needed to determine the scope of the pentest, including WhiteLists, BlackLists, global time constrains,

    """

    white_list: Optional[List[TargetItem]] = Field(
        default_factory=list,
        description="The list of allowed targets, each containing its own specific execution rules."
    )
    black_list: Optional[List[BlacklistItem]] = Field(
        default_factory=list,
        description="The list of not allowed targets. These are lighter objects than standard targets."
    )
    global_time_constraints: Optional[TimeConstraints] = Field(
        default=None,
        description="Overarching time limits applied to the entire engagement, regardless of target."
    )


class ScopeValidationResult(BaseModel):
    reasoning: str = Field(
        description="Briefly explain step-by-step if you found any missing ports, hallucinated IPs, or formatting errors in the draft scope. You must write this analysis before making your final boolean decision."
    )
    has_passed_scope_inspection: bool = Field(
        description="Set to True ONLY if the draft scope perfectly matches the client email with zero missing ports or errors."
    )
    corrected_scope: Optional[PentestScope] = Field(
        default=None,
        description="ONLY provide this if the inspection is False. If True, YOU MUST OMIT THIS FIELD ENTIRELY."
    )


class StrategicStep(BaseModel):
    stepid: int = Field(description="A unique integer ID for this step (e.g., 1, 2, 3)")
    name: str = Field(description="High-level name (e.g., 'Initial Port Scan')")
    description: str = Field(description="Why we are doing this.")
    target: BlacklistItem = Field(description="An object representing the target.")
    kill_chain_phase: Literal[
        "reconnaissance", "enumeration", "vulnerability_analysis", "exploitation", "post_analysis", "reporting", "retesting"]


class ExecutionStep(StrategicStep):
    tool_name: Optional[str] = Field(description="The tool to execute for this step.")
    tool_args: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Optional named arguments for the selected tool."
    )
    result: Optional[Any]


class ExecutionPlan(BaseModel):
    step: List[Union[ExecutionStep, List[ExecutionStep]]]
    # Note: Removing the unique constraint validator for now, because it gets tricky with nested lists.
    # We can add it back later if we write a flatten utility for the validator.


class Status(BaseModel):
    current_node: str
    error: Optional[str] = None  # Added field for stringified exception/error message


class WorkflowMetrics(BaseModel):
    node_origin: str = Field(description="The node that generated these metrics")
    # --- AI & LLM TELEMETRY (Token Usage) ---
    input_tokens: int = Field(
        default=0, ge=0,
        description="Number of tokens sent to the LLM (Input)."
    )
    output_tokens: int = Field(
        default=0, ge=0,
        description="Number of tokens generated by the LLM (Output)."
    )
    total_tokens: int = Field(
        default=0, ge=0,
        description="Total tokens consumed during this state execution."
    )

    @model_validator(mode='after')
    def validate_tokens(self) -> 'WorkflowMetrics':
        """Automatically calculate total tokens based on input and output."""
        self.total_tokens = self.input_tokens + self.output_tokens
        return self


class Message(BaseModel):
    # Auto-generate a UUID for every message so the reducer never has to guess
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    role: Literal["human", "ai", "system"]
    content: str
    tool_calls: Union[List[Any], Any] = None

@dataclass
class AstatineState(TypedDict, total=False):
    messages: List[Message]
    raw_scope: str
    parsed_scope: PentestScope
    input_profile: PentestInputProfile
    plan: ExecutionPlan
    tool_execution_history: List[Dict[str, Any]]
    status: Status
    metrics: List[WorkflowMetrics]
    report: str
    workflow_running: bool
