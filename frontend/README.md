# Astatine Frontend

The `frontend` directory contains the web interface for the Astatine platform, providing a modern dashboard for managing penetration testing engagements.

## 📱 User Interfaces

### 1. Pro UI (`frontend/pro-ui`)
The primary, feature-rich dashboard for production use.
- **`index.html`**: The main application structure.
- **`app.js`**: Vanilla JavaScript application handling state, API communication, and dynamic UI updates.
- **`style.css`**: Custom CSS providing both Light and Dark themes.

### 2. Test UI (`frontend/test-ui`)
A simplified version of the interface used for debugging and rapid testing of backend features.

## 🚀 Key Features

- **Real-Time Status Polling**: Automatically polls the backend to track the workflow's progression through different AI nodes.
- **Interactive AI Assistant**: A chat interface for Human-in-the-Loop (HITL) interactions during the scoping and planning phases.
- **Visual Progress Tracking**: A dynamic progress bar and node-status indicator in the Dashboard.
- **Scope Manager**: A dedicated interface for reviewing, editing, and adding assets to the pentest scope (White-list and Black-list).
- **Report Viewer**: Integrated Markdown renderer for viewing and downloading the final pentest report.
- **Dark Mode Support**: Fully themed interface with a persistent theme toggle.

## 🏗 State Management

The frontend uses a global `appState` object to manage:
- User authentication tokens.
- Selected Project and Investigation IDs.
- Current workflow status and token metrics.
- In-memory cache of scope assets and chat history.

## 🚥 Local Development

To run the frontend locally for development:
1.  Ensure the Astatine API is running (defaults to `https://astatine.banaantje.be/api/v1`).
2.  Open `frontend/pro-ui/index.html` in a web browser.
3.  Login with your credentials.

> **Note**: For production, the frontend is served by Nginx as static assets.
