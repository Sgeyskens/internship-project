\c astatine

CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS pgcrypto; -- Ensure pgcrypto is available for hashing

-- 1. TABLES
CREATE TABLE IF NOT EXISTS USERS (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    email CITEXT NOT NULL UNIQUE,
    role VARCHAR(255) NOT NULL DEFAULT 'READER',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    password_changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS CLIENTS (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS PROJECTS (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    client_id UUID REFERENCES CLIENTS (id) ON DELETE SET NULL, -- Linked to Client
    name VARCHAR(255) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS PROJECT_USERS (
    project_id UUID REFERENCES PROJECTS (id) ON DELETE CASCADE,
    user_id    UUID REFERENCES USERS (id) ON DELETE CASCADE,
    user_role  VARCHAR(255) NOT NULL DEFAULT 'READER',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (project_id, user_id)
);

CREATE TABLE IF NOT EXISTS INVESTIGATIONS (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID REFERENCES PROJECTS (id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'idle', -- idle, running, error, completed
    current_node VARCHAR(255) NOT NULL DEFAULT 'idle',
    error_message TEXT,
    raw_scope TEXT,
    input_profile JSONB DEFAULT '{}'::jsonb,
    report TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS SCOPE (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id UUID REFERENCES INVESTIGATIONS (id) ON DELETE CASCADE,
    white_list JSONB DEFAULT '[]'::jsonb,
    black_list JSONB DEFAULT '[]'::jsonb,
    global_time_constraints JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT unique_scope_per_investigation UNIQUE (investigation_id)
);

CREATE TABLE IF NOT EXISTS MESSAGE_HISTORY (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id UUID REFERENCES INVESTIGATIONS (id) ON DELETE CASCADE,
    user_id UUID REFERENCES USERS (id) ON DELETE SET NULL, -- Allowed NULL for AI/System
    sender_type VARCHAR(10) NOT NULL CHECK (sender_type IN ('human', 'ai', 'system')),
    message TEXT NOT NULL,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS EXECUTION_PLAN (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id UUID REFERENCES INVESTIGATIONS (id) ON DELETE CASCADE,
    step_id INT,
    name TEXT NOT NULL,
    description TEXT,
    target JSONB  NOT NULL DEFAULT '{}'::jsonb,
    phase VARCHAR(255) NOT NULL CHECK (phase IN ('reconnaissance', 'enumeration', 'vulnerability_analysis', 'exploitation', 'post_analysis', 'reporting', 'retesting')),
    tool_name varchar(255),
    tool_args JSONB DEFAULT '{}'::jsonb,
    result JSONB DEFAULT '{}'::jsonb,
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'SKIPPED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

);

CREATE TABLE IF NOT EXISTS WORKFLOW_METRICS (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id UUID REFERENCES INVESTIGATIONS (id) ON DELETE CASCADE,
    node_origin VARCHAR(255) NOT NULL,
    input_tokens INT DEFAULT 0,
    output_tokens INT DEFAULT 0,
    total_tokens INT DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS USER_SESSIONS (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES USERS (id) ON DELETE CASCADE,
    session_token_hash TEXT NOT NULL UNIQUE,
    ip_address INET,
    user_agent TEXT,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. INDEXES
CREATE INDEX idx_users_username ON USERS(username);
CREATE INDEX idx_users_email ON USERS(email);
CREATE INDEX idx_msg_investigation_id ON MESSAGE_HISTORY(investigation_id);
CREATE INDEX idx_exec_plan_investigation_id ON EXECUTION_PLAN(investigation_id);
CREATE INDEX idx_sessions_token ON USER_SESSIONS(session_token_hash);
CREATE INDEX idx_sessions_user_id ON USER_SESSIONS(user_id);
CREATE INDEX idx_investigations_project_id ON INVESTIGATIONS(project_id);

-- 3. FUNCTIONS
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION update_password_changed_at()
RETURNS TRIGGER AS $$
BEGIN
    IF (NEW.password_hash <> OLD.password_hash) THEN
       NEW.password_changed_at = NOW();
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 4. TRIGGERS
CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON USERS FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_clients_updated_at BEFORE UPDATE ON CLIENTS FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_projects_updated_at BEFORE UPDATE ON PROJECTS FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_project_users_updated_at BEFORE UPDATE ON PROJECT_USERS FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_investigations_updated_at BEFORE UPDATE ON INVESTIGATIONS FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_scope_updated_at BEFORE UPDATE ON SCOPE FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_message_history_updated_at BEFORE UPDATE ON MESSAGE_HISTORY FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_password_changed_at BEFORE UPDATE ON USERS FOR EACH ROW EXECUTE FUNCTION update_password_changed_at();
CREATE TRIGGER trg_execution_plan_updated_at BEFORE UPDATE ON EXECUTION_PLAN FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_user_sessions_updated_at BEFORE UPDATE ON USER_SESSIONS FOR EACH ROW EXECUTE FUNCTION set_updated_at();
