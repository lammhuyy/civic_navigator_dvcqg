# Civic Navigator — Software Requirements Specification

```
Document ID   : CNV-SRS-001
Version       : 1.0.0
Status        : APPROVED — ready for development
Portal target : Cổng Dịch vụ công Quốc gia (DVCQG) · dichvucong.gov.vn
Language      : Agent UI fully Vietnamese
Decisions     : Instruction-only · DVCQG only · Vietnamese UI · Hard Handoff login
LLM provider  : OpenRouter (https://openrouter.ai/api/v1)
```

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [System Architecture](#2-system-architecture)
3. [Component Specifications](#3-component-specifications)
   - 3.1 [Chrome Extension — Sidebar Panel](#31-chrome-extension--sidebar-panel)
   - 3.2 [Chrome Extension — Content Script](#32-chrome-extension--content-script)
   - 3.3 [FastAPI Backend](#33-fastapi-backend)
   - 3.4 [LangGraph Agent](#34-langgraph-agent)
   - 3.5 [OpenRouter LLM Integration](#35-openrouter-llm-integration)
   - 3.6 [Tavily Search Integration](#36-tavily-search-integration)
4. [Agent Behavior Specification](#4-agent-behavior-specification)
   - 4.1 [Action Tier Model](#41-action-tier-model)
   - 4.2 [Agent State Machine](#42-agent-state-machine)
   - 4.3 [Login Handling — Hard Handoff](#43-login-handling--hard-handoff)
   - 4.4 [Personal Data Handling — Handoff](#44-personal-data-handling--handoff)
   - 4.5 [Recovery Behavior](#45-recovery-behavior)
5. [Message & Data Contracts](#5-message--data-contracts)
   - 5.1 [WebSocket Message Protocol](#51-websocket-message-protocol)
   - 5.2 [Screenshot Payload](#52-screenshot-payload)
   - 5.3 [Session State Schema](#53-session-state-schema)
6. [UI/UX Requirements](#6-uiux-requirements)
   - 6.1 [Sidebar Panel Layout](#61-sidebar-panel-layout)
   - 6.2 [Overlay Highlight Specification](#62-overlay-highlight-specification)
   - 6.3 [Vietnamese Copy — Standard Phrases](#63-vietnamese-copy--standard-phrases)
7. [Non-Functional Requirements](#7-non-functional-requirements)
8. [Privacy & Security Constraints](#8-privacy--security-constraints)
9. [Scope Boundaries](#9-scope-boundaries)
10. [Glossary](#10-glossary)

---

## 1. Project Overview

### 1.1 Purpose

Civic Navigator is a Chrome extension + AI backend that guides Vietnamese citizens through administrative procedures on Cổng Dịch vụ công Quốc gia (DVCQG, dichvucong.gov.vn). The system acts as an intelligent, conversational guide: it understands the user's intent in Vietnamese, silently searches for current procedure tutorials, analyzes the live portal screen via vision model, and provides step-by-step instructions telling the user exactly where to click and what to do.

The system does NOT autonomously click, fill, or submit on behalf of the user. The user always performs actions. The agent always instructs.

### 1.2 Core Mental Model

```
Agent role  : Knowledgeable guide who has done this before
User role   : Person in control of their own browser
Interaction : Agent sees screen → agent instructs → user acts → agent verifies → repeat
```

### 1.3 Decisions Log

The following product decisions are FIXED and must not be re-opened during development:

| Decision | Chosen Option | Rationale |
|---|---|---|
| Interaction mode | Instruction-only (no autonomous clicking) | Simplicity, user trust, safety |
| Target portal | DVCQG (dichvucong.gov.vn) only | Single focused demo scope |
| Agent UI language | Vietnamese only | Authentic to target users |
| Login handling | Hard Handoff — agent pauses and looks away | Privacy, trust |
| LLM provider | OpenRouter API | Convenience, model flexibility |

### 1.4 Demo Scenario (Primary)

The single scenario that must work flawlessly for the hackathon demo:

```
Procedure : Gia hạn hộ chiếu (Passport renewal)
Portal    : dichvucong.gov.vn
User flow : User opens portal in Chrome → opens extension sidebar → types intent
            in Vietnamese → agent guides through full procedure → user completes
```

---

## 2. System Architecture

### 2.1 High-Level Diagram

```
┌──────────────────────────────────────────────────────────────┐
│                      CHROME BROWSER                          │
│                                                              │
│  ┌─────────────────────┐    ┌────────────────────────────┐  │
│  │   SIDEBAR PANEL     │    │   ACTIVE TAB               │  │
│  │   (React app,       │    │   dichvucong.gov.vn         │  │
│  │    extension page)  │    │                            │  │
│  │                     │    │  ┌──────────────────────┐  │  │
│  │  • Chat messages    │    │  │  CONTENT SCRIPT      │  │  │
│  │  • Progress bar     │◄───┼──┤  • Overlay injection │  │  │
│  │  • Step indicator   │    │  │  • DOM reading       │  │  │
│  │  • Status display   │    │  │  • captureVisibleTab │  │  │
│  └────────┬────────────┘    │  └──────────────────────┘  │  │
│           │                 └────────────────────────────┘  │
│           │ WebSocket (ws://)                                │
└───────────┼──────────────────────────────────────────────────┘
            │
            ▼
┌──────────────────────────────────────────────────────────────┐
│                    FASTAPI BACKEND                           │
│                                                              │
│  ┌───────────────────────────────────────────────────────┐  │
│  │                  LANGGRAPH AGENT                      │  │
│  │                                                       │  │
│  │  [intent_parse] → [search] → [plan_build] →          │  │
│  │  [step_execute] → [screenshot_analyze] →             │  │
│  │  [instruction_emit] → [await_user] →                 │  │
│  │  [state_verify] → (loop or complete)                 │  │
│  └────────┬────────────────┬──────────────┬─────────────┘  │
│           │                │              │                  │
│           ▼                ▼              ▼                  │
│     OpenRouter API    Tavily API    Session State            │
│     (LLM + vision)   (web search)  (in-memory dict)         │
└──────────────────────────────────────────────────────────────┘
```

### 2.2 Communication Flow

```
1. User types message in sidebar
2. Sidebar sends WS message {type: "user_message", text: "..."}
3. Backend agent receives, begins processing
4. Agent emits streaming tokens via WS {type: "agent_token", token: "..."}
5. When agent needs screenshot: sends WS {type: "request_screenshot"}
6. Content script captures tab, sidebar relays {type: "screenshot", data: "<base64>"}
7. Agent sends WS {type: "inject_overlay", selector: "...", label: "..."}
8. Content script injects visual highlight on portal page
9. Agent emits instruction to user via WS tokens
10. User acts on portal, tells agent "Xong rồi" or clicks done button
11. Agent requests new screenshot to verify state → loop
```

### 2.3 Technology Stack

| Layer | Technology | Version |
|---|---|---|
| Extension UI framework | React | 18.x |
| Extension build tool | Vite | 5.x |
| Extension manifest | Manifest V3 | — |
| Backend framework | FastAPI | 0.111.x |
| Backend language | Python | 3.11+ |
| Agent framework | LangGraph | 0.2.x |
| LLM provider | OpenRouter | API v1 |
| LLM model (text) | `google/gemini-2.0-flash-001` (default) | — |
| LLM model (vision) | `google/gemini-2.0-flash-001` (supports vision) | — |
| Search API | Tavily | v1 |
| Real-time comms | WebSocket (native FastAPI) | — |
| Session state | Python in-memory dict | — |
| CSS framework | Tailwind CSS | 3.x |

> **Note on model selection:** OpenRouter is the API gateway. The actual model can be changed by updating the `model` string in the config. The default `google/gemini-2.0-flash-001` supports both text and vision. If the team prefers `openai/gpt-4o` or `anthropic/claude-sonnet-4-5`, change only the config constant — no other code changes needed.

---

## 3. Component Specifications

### 3.1 Chrome Extension — Sidebar Panel

**Type:** Extension side panel (chrome.sidePanel API, MV3)

**Responsibilities:**
- Render the chat interface (user messages, agent messages, system status)
- Display current procedure progress (step N of M)
- Relay screenshots from content script to backend
- Relay overlay injection commands from backend to content script
- Provide a "Done" / "Xong rồi" button for Handoff steps
- Display the Hard Handoff login screen (agent-looks-away state)

**File structure:**
```
extension/
├── manifest.json
├── src/
│   ├── panel/
│   │   ├── Panel.tsx          # Root sidebar component
│   │   ├── ChatFeed.tsx       # Scrollable message list
│   │   ├── MessageBubble.tsx  # Individual message rendering
│   │   ├── ProgressBar.tsx    # Step N of M display
│   │   ├── HandoffScreen.tsx  # Login / data handoff overlay
│   │   ├── StatusBar.tsx      # Agent status indicator
│   │   └── useWebSocket.ts    # WS connection hook
│   ├── content/
│   │   ├── content.ts         # Content script entry
│   │   └── overlay.ts         # Highlight overlay logic
│   └── background/
│       └── background.ts      # Service worker (MV3)
├── panel.html                 # HTML entry for side panel
└── vite.config.ts
```

**Message types the panel handles (from backend via WebSocket):**

| `type` | Action |
|---|---|
| `agent_token` | Append token to current agent message bubble |
| `agent_message_end` | Finalize current agent message bubble |
| `system_status` | Update status bar text |
| `step_update` | Update progress bar (current_step, total_steps, step_label) |
| `request_screenshot` | Trigger captureVisibleTab, send result back |
| `inject_overlay` | Forward to content script via chrome.tabs.sendMessage |
| `clear_overlay` | Forward clear command to content script |
| `handoff_start` | Show HandoffScreen component (blocks chat) |
| `handoff_end` | Hide HandoffScreen, resume chat |
| `login_handoff_start` | Show login-specific HandoffScreen variant |
| `login_handoff_end` | Hide login HandoffScreen, resume |
| `procedure_complete` | Show completion state in panel |

**Message types the panel sends (to backend via WebSocket):**

| `type` | Payload |
|---|---|
| `user_message` | `{ text: string }` |
| `screenshot` | `{ data: string (base64 PNG), width: number, height: number }` |
| `user_done` | `{}` (user clicked "Xong rồi" / "Đã đăng nhập") |
| `session_init` | `{ session_id: string, current_url: string }` |

### 3.2 Chrome Extension — Content Script

**Type:** Content script injected into all pages matching `*://dichvucong.gov.vn/*`

**Responsibilities:**
- Receive overlay injection commands from sidebar panel via `chrome.runtime.onMessage`
- Inject highlight overlay div onto the portal page
- Remove overlay on command
- Report current URL to sidebar on navigation events

**Overlay injection spec:**

```typescript
// Message received from panel:
interface InjectOverlayMessage {
  type: "inject_overlay"
  // One of: CSS selector string OR bounding box coordinates
  selector?: string           // e.g. "#btn-submit", ".next-step-btn"
  bbox?: {                    // Absolute page coordinates (from vision model output)
    x: number
    y: number
    width: number
    height: number
  }
  label: string               // Vietnamese label shown above the highlight
                              // e.g. "Nhấn vào đây"
}
```

**Overlay DOM structure injected:**

```html
<div id="civic-nav-overlay-container">
  <div class="civic-nav-highlight">
    <div class="civic-nav-highlight-label">Nhấn vào đây</div>
    <!-- pulsing border applied via CSS animation -->
  </div>
</div>
```

**Overlay CSS requirements:**
- `position: fixed` on container, `z-index: 2147483647` (max)
- Highlight border: `2px solid #4ade80` (green)
- Pulsing animation: box-shadow glow cycling every 1.5s
- Label: white text on semi-transparent dark background, positioned above the target element
- Must not block click events on the underlying element (`pointer-events: none` on overlay)

**Content script must NOT:**
- Read, log, or transmit any form field values
- Intercept or modify form submissions
- Read cookies or localStorage

### 3.3 FastAPI Backend

**Entry point:** `backend/main.py`

**Endpoints:**

```
GET  /health                    → 200 OK, {"status": "ok"}
WS   /ws/{session_id}           → WebSocket connection for one user session
```

**WebSocket session lifecycle:**
1. Client connects to `/ws/{session_id}` where `session_id` is a UUID generated by the extension
2. Server creates a new `AgentSession` object in memory keyed by `session_id`
3. Server sends `{"type": "connected", "session_id": "..."}`
4. Bidirectional message exchange begins (see Section 5.1)
5. On disconnect: session state is retained for 10 minutes, then purged

**Concurrency model:** Each WebSocket connection runs its own async agent loop. Use `asyncio` throughout. The LangGraph agent runs in the same event loop via `async` nodes.

**File structure:**
```
backend/
├── main.py                    # FastAPI app, WS endpoint
├── agent/
│   ├── graph.py               # LangGraph state machine definition
│   ├── nodes.py               # Individual node implementations
│   ├── state.py               # AgentState TypedDict
│   └── prompts.py             # All LLM prompt templates
├── services/
│   ├── openrouter.py          # OpenRouter API client
│   ├── tavily.py              # Tavily search client
│   └── vision.py             # Screenshot analysis helpers
├── models/
│   └── messages.py            # Pydantic models for WS messages
└── config.py                  # Environment config (API keys, model names)
```

**Environment variables required:**

```bash
OPENROUTER_API_KEY=sk-or-...
TAVILY_API_KEY=tvly-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=google/gemini-2.0-flash-001
```

### 3.4 LangGraph Agent

**State definition (`AgentState`):**

```python
from typing import TypedDict, Optional, List, Literal

class ProcedureStep(TypedDict):
    step_number: int
    total_steps: int
    label_vi: str                    # Vietnamese step label, e.g. "Tải lên giấy tờ"
    expected_url_pattern: str        # Regex or substring to match expected URL
    action_tier: Literal["inform", "confirm", "handoff"]
    instruction_vi: str              # Full Vietnamese instruction for user
    field_name: Optional[str]        # For handoff steps: which field to fill
    is_personal_data: bool           # True = trigger Handoff mechanism
    completed: bool

class AgentState(TypedDict):
    session_id: str
    conversation_history: List[dict]     # {role, content} pairs
    user_intent: Optional[str]           # Parsed intent, e.g. "gia hạn hộ chiếu"
    procedure_name: Optional[str]        # Human-readable procedure name
    procedure_steps: List[ProcedureStep]
    current_step_index: int
    search_results_raw: Optional[str]    # Raw tutorial text from Tavily
    last_screenshot_b64: Optional[str]   # Most recent screenshot (base64)
    last_page_analysis: Optional[dict]   # Vision model's analysis of last screenshot
    current_url: Optional[str]
    login_required: bool
    login_completed: bool
    session_status: Literal[
        "idle",
        "parsing_intent",
        "searching",
        "planning",
        "awaiting_login",
        "executing",
        "awaiting_user",
        "verifying",
        "recovering",
        "complete",
        "error"
    ]
    error_message: Optional[str]
    recovery_attempts: int               # Max 3 before escalating to user
```

**Graph nodes:**

```
parse_intent
    ↓
search_tutorials          (silent — no user-visible output during this node)
    ↓
build_procedure_plan
    ↓
check_login_required
    ↓ (if login needed)                   ↓ (if not needed)
emit_login_handoff                        (skip)
    ↓
await_login_completion
    ↓
execute_step
    ↓
request_screenshot
    ↓
analyze_screenshot
    ↓
emit_instruction           → await_user_action
    ↓ (user signals done)
verify_state
    ↓ (state OK)            ↓ (state unexpected)
advance_step               recover
    ↓                           ↓ (after recovery)
(loop to execute_step)     (loop to execute_step or escalate)
    ↓ (all steps done)
emit_completion
```

**Node: `parse_intent`**

Input: raw user message text
Output: `user_intent` (normalized string), `procedure_name`

Prompt contract:
```
SYSTEM: You are a Vietnamese government portal assistant. Extract the administrative 
procedure the user wants to complete. Return JSON only:
{"intent": "<short_english_key>", "procedure_name_vi": "<Vietnamese name>"}

Common intents: passport_renewal, cccd_renewal, household_registration, 
birth_certificate, marriage_registration, driver_license_renewal

USER: <user message>
```

**Node: `search_tutorials`**

- Runs silently. Does NOT emit any message to the user.
- Emits `{"type": "system_status", "text": "Đang tìm hiểu quy trình..."}` to sidebar
- Constructs 2 Tavily search queries:
  1. `"hướng dẫn {procedure_name_vi} dichvucong.gov.vn 2024"`
  2. `"{procedure_name_vi} cổng dịch vụ công quốc gia các bước"`
- Combines and deduplicates results
- Stores raw text in `search_results_raw`

**Node: `build_procedure_plan`**

Input: `search_results_raw`, `user_intent`
Output: `procedure_steps` (list of `ProcedureStep`)

Prompt contract:
```
SYSTEM: You are building a step-by-step procedure plan for guiding a Vietnamese 
citizen through dichvucong.gov.vn. Parse the tutorial text and return a JSON array 
of steps. Each step must include: step_number, total_steps, label_vi, 
expected_url_pattern, action_tier ("inform"|"confirm"|"handoff"), instruction_vi, 
field_name (null if N/A), is_personal_data (bool).

Rules:
- action_tier = "handoff" for ANY step that requires personal data input
- action_tier = "confirm" for form submissions, file uploads, clicking Next/Submit
- action_tier = "inform" for navigation, scrolling, reading content
- instruction_vi must be written in simple, clear, warm Vietnamese
- is_personal_data = true for: CMND/CCCD number, full name, date of birth, 
  address, phone number, email, tax code, household book number

Return JSON array only, no other text.

TUTORIAL TEXT:
{search_results_raw}
```

**Node: `check_login_required`**

- Checks if `procedure_steps` contains a login step OR if `current_url` is a login page pattern
- Sets `login_required = True` if login step found
- Transitions to `emit_login_handoff` if `login_required` and not `login_completed`

**Node: `emit_login_handoff`**

- Emits `{"type": "login_handoff_start"}` to sidebar
- Emits a chat message (streamed):
  ```
  Để tiếp tục, bạn cần đăng nhập vào Cổng Dịch vụ công Quốc gia.
  
  Tôi sẽ không nhìn vào thông tin đăng nhập của bạn.
  
  Vui lòng đăng nhập, sau đó nhấn "Đã đăng nhập" để tiếp tục.
  ```
- Sets `session_status = "awaiting_login"`
- Waits for `{"type": "user_done"}` from sidebar
- On receipt: sets `login_completed = True`, emits `{"type": "login_handoff_end"}`

**Node: `execute_step`**

Gets `current_step = procedure_steps[current_step_index]`

Emits:
```json
{
  "type": "step_update",
  "current_step": 2,
  "total_steps": 7,
  "step_label": "Điền thông tin cá nhân"
}
```

Branches:
- If `is_personal_data = True` → transition to `handoff_personal_data` sub-flow (see Section 4.4)
- Else → proceed to `request_screenshot`

**Node: `request_screenshot`**

- Emits `{"type": "request_screenshot"}` to sidebar
- Awaits `{"type": "screenshot", "data": "...", "width": ..., "height": ...}`
- Stores in `last_screenshot_b64`

**Node: `analyze_screenshot`**

Sends screenshot to vision model via OpenRouter. Prompt:

```
SYSTEM: You are analyzing a screenshot of dichvucong.gov.vn to help guide a user 
through a procedure. Identify the current page and relevant UI elements.

Return JSON only:
{
  "page_identified": "<page name in Vietnamese>",
  "current_url_visible": "<URL shown in address bar if visible>",
  "target_element": {
    "description": "<what element should be clicked/interacted with>",
    "visible": true/false,
    "approximate_bbox": {"x": 0, "y": 0, "width": 0, "height": 0},
    "css_selector_guess": "<best guess CSS selector, null if unknown>"
  },
  "page_matches_expected": true/false,
  "unexpected_elements": ["<error message if any>", "<popup if any>"],
  "confidence": "high"/"medium"/"low"
}

CURRENT PROCEDURE STEP:
{current_step.instruction_vi}

EXPECTED URL PATTERN:
{current_step.expected_url_pattern}
```

**Node: `emit_instruction`**

- If `action_tier = "inform"`:
  - Emits overlay inject command with `bbox` from analysis
  - Streams instruction text to user
  - Auto-advances after 1.5s (no user confirmation needed)

- If `action_tier = "confirm"`:
  - Emits overlay inject command
  - Streams instruction text ending with: `"Bạn đồng ý để tôi tiếp tục không?"`
  - Sets `session_status = "awaiting_user"`
  - Awaits `user_done` signal

- If `action_tier = "handoff"` (non-personal-data confirm type):
  - Streams: `"Bạn hãy [action]. Nhấn 'Xong rồi' khi bạn đã hoàn thành."`
  - Emits `{"type": "handoff_start"}`
  - Awaits `user_done`
  - Emits `{"type": "handoff_end"}`

**Node: `verify_state`**

- Requests new screenshot
- Calls vision model to check if state matches expected post-step state
- If `page_matches_expected = True` AND `unexpected_elements` empty:
  - Advance `current_step_index`
  - If `current_step_index >= len(procedure_steps)`: → `emit_completion`
  - Else: → `execute_step`
- If mismatch: → `recover`

**Node: `recover`**

- Increments `recovery_attempts`
- If `recovery_attempts <= 2`:
  - Emits: `"Có vẻ có gì đó khác với trang. Để tôi kiểm tra lại..."`
  - Re-requests screenshot
  - Re-analyzes
  - If still mismatched and error visible: explains error to user in Vietnamese
  - → back to `execute_step`
- If `recovery_attempts > 2`:
  - Emits: `"Tôi gặp khó khăn với bước này. Bạn có thể mô tả bạn đang thấy gì trên màn hình không?"`
  - Sets `session_status = "awaiting_user"` for manual re-orientation

**Node: `emit_completion`**

Streams:
```
✓ Hoàn thành! Bạn đã hoàn tất {procedure_name_vi} thành công.

[Summary of what was submitted, any confirmation numbers visible on screen]

Bạn có thể đóng trợ lý này hoặc bắt đầu một thủ tục mới.
```

### 3.5 OpenRouter LLM Integration

**Base URL:** `https://openrouter.ai/api/v1`

**Auth header:** `Authorization: Bearer {OPENROUTER_API_KEY}`

**Required additional headers:**
```
HTTP-Referer: https://civic-navigator.local
X-Title: Civic Navigator
```

**Text completion call pattern:**

```python
import httpx

async def call_llm(messages: list[dict], stream: bool = False) -> str | AsyncIterator:
    payload = {
        "model": config.OPENROUTER_MODEL,
        "messages": messages,
        "max_tokens": 2000,
        "temperature": 0.2,    # Low temperature for consistent procedure plans
        "stream": stream,
    }
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{config.OPENROUTER_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
                "HTTP-Referer": "https://civic-navigator.local",
                "X-Title": "Civic Navigator",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=60.0,
        )
    return response.json()["choices"][0]["message"]["content"]
```

**Vision call pattern (screenshot analysis):**

```python
async def call_vision(screenshot_b64: str, prompt: str) -> dict:
    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/png;base64,{screenshot_b64}"
                    }
                },
                {
                    "type": "text",
                    "text": prompt
                }
            ]
        }
    ]
    result = await call_llm(messages, stream=False)
    # Strip markdown code fences if present before JSON parse
    clean = result.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return json.loads(clean)
```

**Streaming pattern (for agent instructions to user):**

When `stream=True`, iterate over SSE chunks and emit each token via WebSocket:

```python
async for chunk in stream_response:
    token = chunk["choices"][0]["delta"].get("content", "")
    if token:
        await websocket.send_json({"type": "agent_token", "token": token})
await websocket.send_json({"type": "agent_message_end"})
```

### 3.6 Tavily Search Integration

**Client:** `tavily-python` package

**Search call pattern:**

```python
from tavily import TavilyClient

client = TavilyClient(api_key=config.TAVILY_API_KEY)

async def search_procedure_tutorial(procedure_name_vi: str) -> str:
    queries = [
        f"hướng dẫn {procedure_name_vi} dichvucong.gov.vn 2024",
        f"{procedure_name_vi} cổng dịch vụ công quốc gia các bước thực hiện",
    ]
    all_results = []
    for query in queries:
        result = client.search(
            query=query,
            search_depth="advanced",
            max_results=3,
            include_answer=True,
        )
        for r in result.get("results", []):
            all_results.append(f"SOURCE: {r['url']}\n{r['content']}")
    return "\n\n---\n\n".join(all_results)
```

**Search is always silent.** No search queries, URLs, or result snippets are ever shown to the user.

---

## 4. Agent Behavior Specification

### 4.1 Action Tier Model

Every agent action is classified into one of three tiers. This classification is embedded in `ProcedureStep.action_tier` and determines agent behavior.

```
┌─────────────────────────────────────────────────────────────────┐
│ TIER 1 — INFORM                                                 │
│ Color code: green                                               │
│                                                                 │
│ Applies to: Navigation, reading page content, scrolling,        │
│             pointing out elements                               │
│                                                                 │
│ Agent behavior:                                                 │
│   • Emit overlay highlight on target element                    │
│   • Stream instruction to user (what they should do/see)        │
│   • Auto-advance after brief pause (1.5s) OR immediately        │
│     if user acts                                                │
│   • Does NOT wait for explicit user confirmation                │
│                                                                 │
│ Example instruction:                                            │
│   "Trang đã tải thành công. Bạn đang ở trang Dịch vụ công.    │
│    Tôi đang tìm nút Hộ chiếu..."                               │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│ TIER 2 — CONFIRM                                                │
│ Color code: amber                                               │
│                                                                 │
│ Applies to: Clicking Next/Submit buttons, selecting options,    │
│             uploading non-sensitive files                       │
│                                                                 │
│ Agent behavior:                                                 │
│   • Emit overlay highlight on target element                    │
│   • Stream instruction ending with confirmation request         │
│   • Display "Xong rồi" button in sidebar                       │
│   • WAIT for user to click "Xong rồi" before advancing         │
│   • Do NOT advance automatically                               │
│                                                                 │
│ Example instruction:                                            │
│   "Tôi thấy nút 'Tiếp theo' ở góc phải phía dưới. Vui lòng   │
│    nhấn vào đó để sang bước tiếp theo. Nhấn 'Xong rồi' khi   │
│    bạn đã nhấn nút."                                           │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│ TIER 3 — HANDOFF                                                │
│ Color code: red                                                 │
│                                                                 │
│ Applies to: Any field requiring personal data:                  │
│   - CMND / CCCD / Passport number                              │
│   - Full name (họ và tên)                                      │
│   - Date of birth                                               │
│   - Home address                                                │
│   - Phone number / email                                        │
│   - Tax identification number                                   │
│   - Household book number (sổ hộ khẩu)                        │
│   Also applies to: file uploads of ID documents                │
│                                                                 │
│ Agent behavior:                                                 │
│   • Emit "handoff_start" to sidebar                            │
│   • HandoffScreen component renders (covers chat)              │
│   • Stream instruction: what field to fill, what format        │
│   • Agent does NOT take screenshots during handoff             │
│   • Agent does NOT analyze any input during handoff            │
│   • Sidebar shows only: field description + "Xong rồi" btn    │
│   • On "Xong rồi": emit "handoff_end", resume normal flow     │
│                                                                 │
│ Example instruction:                                            │
│   "Vui lòng điền số CCCD của bạn vào ô 'Số CMND/CCCD'.       │
│    Tôi sẽ không nhìn thấy thông tin này. Nhấn 'Xong rồi'     │
│    khi bạn đã điền xong."                                      │
└─────────────────────────────────────────────────────────────────┘
```

### 4.2 Agent State Machine

```
                    ┌─────────┐
                    │  IDLE   │
                    └────┬────┘
                         │ user sends first message
                         ▼
                ┌─────────────────┐
                │ PARSING_INTENT  │
                └────────┬────────┘
                         │
                         ▼
                  ┌────────────┐
                  │ SEARCHING  │ ← silent, emits only status bar update
                  └─────┬──────┘
                         │
                         ▼
                  ┌────────────┐
                  │ PLANNING   │
                  └─────┬──────┘
                         │
              ┌──────────┴──────────┐
              │ login required?      │
             YES                    NO
              │                      │
              ▼                      │
       ┌──────────────┐              │
       │AWAITING_LOGIN│              │
       └──────┬───────┘              │
              │ user_done            │
              └──────────┬───────────┘
                         │
                         ▼
                  ┌────────────┐
                  │ EXECUTING  │◄──────────────────────┐
                  └─────┬──────┘                       │
                         │                             │
                         ▼                             │
               ┌──────────────────┐                   │
               │ AWAITING_USER    │                   │
               └────────┬─────────┘                   │
                         │ user_done                   │
                         ▼                             │
               ┌──────────────────┐                   │
               │   VERIFYING      │                   │
               └────────┬─────────┘                   │
                         │                             │
              ┌──────────┴──────────┐                 │
              │ state OK?            │                 │
             YES                    NO                 │
              │                      │                 │
              │               ┌──────────────┐         │
              │               │  RECOVERING  │         │
              │               └──────┬───────┘         │
              │                      │                 │
              └──────────────────────┴─────────────────┘
                         │ all steps done
                         ▼
                  ┌────────────┐
                  │  COMPLETE  │
                  └────────────┘
```

### 4.3 Login Handling — Hard Handoff

**Trigger conditions (any one is sufficient):**
- `procedure_steps` contains a step with `label_vi` matching `/(đăng nhập|đăng ký tài khoản)/i`
- Vision model identifies the current page as a login page
- HTTP 401 / redirect to login URL detected via content script URL monitoring

**Exact sequence:**

```
1. Agent stops all screenshot capture immediately.

2. Agent emits to sidebar:
   {"type": "login_handoff_start"}

3. Sidebar renders HandoffScreen variant "login" which shows:
   - Icon: lock symbol
   - Title: "Đăng nhập vào Cổng Dịch vụ công"
   - Body: "Vui lòng đăng nhập bằng tài khoản của bạn. Tôi sẽ tiếp tục hỗ trợ 
            bạn sau khi bạn đã đăng nhập xong."
   - Button: "Tôi đã đăng nhập ✓"
   - Note (small text): "Tôi không thu thập hoặc lưu trữ thông tin đăng nhập của bạn."
   
4. Sidebar's "Tôi đã đăng nhập" button is the ONLY interactive element shown.
   Chat is hidden. Screenshot capture is disabled.

5. User logs in manually on the portal tab.

6. User clicks "Tôi đã đăng nhập".

7. Sidebar sends {"type": "user_done"} to backend.

8. Agent sets login_completed = True.

9. Agent emits {"type": "login_handoff_end"}.

10. Sidebar restores normal chat view.

11. Agent requests fresh screenshot to verify login success.

12. Agent continues with execute_step.
```

**The agent must NOT:**
- Take any screenshot while `session_status = "awaiting_login"`
- Send any message to the content script while in this state
- Infer or log the user's credentials in any form

### 4.4 Personal Data Handling — Handoff

**Fields that always trigger Tier 3 Handoff:**

```python
PERSONAL_DATA_FIELDS = [
    "cmnd", "cccd", "passport_number",      # ID numbers
    "ho_ten", "full_name",                   # Name
    "ngay_sinh", "date_of_birth",            # Date of birth
    "dia_chi", "address",                    # Address
    "so_dien_thoai", "phone",               # Phone
    "email",                                 # Email
    "ma_so_thue", "tax_id",                 # Tax ID
    "so_ho_khau", "household_book",          # Household book
    "so_giay_khai_sinh", "birth_cert_no",   # Birth certificate
]
```

**Handoff instruction template:**

```
Bước này yêu cầu bạn điền {field_description}.

{specific_instruction_about_format_if_needed}

Tôi sẽ không xem hoặc lưu thông tin này. Nhấn "Xong rồi" khi bạn 
đã điền xong ô này.
```

### 4.5 Recovery Behavior

When `verify_state` detects a mismatch:

**Recovery attempt 1 (recovery_attempts = 1):**
```
Emits: "Trang có vẻ hơi khác so với dự kiến. Để tôi kiểm tra lại..."
Action: Re-requests screenshot, re-analyzes, re-attempts instruction
```

**Recovery attempt 2 (recovery_attempts = 2):**
```
Emits: "Có lỗi nhỏ xảy ra. [Describes what agent sees]. Bạn vui lòng thử 
        [specific corrective action]."
Action: Provides corrective instruction based on vision analysis
```

**Recovery attempt 3 (recovery_attempts = 3):**
```
Emits: "Tôi gặp khó khăn với bước này và cần bạn giúp đỡ. Bạn có thể 
        mô tả ngắn gọn bạn đang thấy gì trên màn hình không?"
Action: Sets session_status = "awaiting_user", accepts free-text description,
        uses description to re-orient
```

**Special case — DVCQG broken URL patterns:**

The DVCQG is known to have pages that are not accessible through the GUI and must be navigated to via direct URL. When the agent detects this pattern (vision model reports navigation dead-end or 404-like state), it:

1. Instructs the user to manually navigate to the known direct URL
2. Emits the URL as a copyable text element in the sidebar
3. Instruction: `"Trang này cần truy cập qua đường dẫn trực tiếp. Vui lòng sao chép và dán 
   đường dẫn sau vào thanh địa chỉ: [URL]"`

---

## 5. Message & Data Contracts

### 5.1 WebSocket Message Protocol

All messages are JSON objects with a required `type` field. Additional fields depend on type.

**Backend → Frontend messages:**

```typescript
// Token streaming (agent typing)
{ type: "agent_token"; token: string }

// Signal end of one agent message
{ type: "agent_message_end" }

// Status bar update (silent status, not in chat)
{ type: "system_status"; text: string }

// Procedure progress update
{
  type: "step_update"
  current_step: number      // 1-indexed
  total_steps: number
  step_label: string        // Vietnamese label
  action_tier: "inform" | "confirm" | "handoff"
}

// Request a screenshot from the tab
{ type: "request_screenshot" }

// Inject highlight overlay on portal page
{
  type: "inject_overlay"
  label: string             // Vietnamese label shown above highlight
  bbox?: { x: number; y: number; width: number; height: number }
  selector?: string
}

// Remove overlay
{ type: "clear_overlay" }

// Show login handoff screen
{ type: "login_handoff_start" }

// Hide login handoff screen
{ type: "login_handoff_end" }

// Show data handoff screen (for personal data fields)
{
  type: "handoff_start"
  field_description: string   // Vietnamese description of the field
}

// Hide data handoff screen
{ type: "handoff_end" }

// Procedure fully complete
{
  type: "procedure_complete"
  procedure_name_vi: string
  summary: string             // What was submitted
}

// Connected confirmation
{ type: "connected"; session_id: string }
```

**Frontend → Backend messages:**

```typescript
// Initial session setup
{
  type: "session_init"
  session_id: string
  current_url: string
}

// User typed and sent a message
{ type: "user_message"; text: string }

// Screenshot captured from tab
{
  type: "screenshot"
  data: string      // base64-encoded PNG
  width: number
  height: number
  url: string       // current tab URL at time of capture
}

// User signals completion of a Confirm or Handoff step
{ type: "user_done" }
```

### 5.2 Screenshot Payload

Screenshots are captured via `chrome.tabs.captureVisibleTab(null, { format: "png" })`.

```typescript
interface ScreenshotPayload {
  type: "screenshot"
  data: string      // base64 PNG, WITHOUT the data:image/png;base64, prefix
  width: number     // viewport width in CSS pixels
  height: number    // viewport height in CSS pixels
  url: string       // window.location.href at moment of capture
  timestamp: number // Date.now()
}
```

**Size constraint:** Screenshots should be captured at the default device pixel ratio. Do not upscale. If the base64 string exceeds 3MB, resize to max 1280px width before encoding.

### 5.3 Session State Schema

```python
# In-memory session store: Dict[session_id: str, AgentSession]

@dataclass
class AgentSession:
    session_id: str
    websocket: WebSocket
    state: AgentState
    created_at: float          # time.time()
    last_activity: float       # updated on every message
    
# Cleanup: sessions inactive for > 600 seconds are purged
SESSION_TTL_SECONDS = 600
```

---

## 6. UI/UX Requirements

### 6.1 Sidebar Panel Layout

```
┌─────────────────────────────────────┐
│ 🇻🇳 Civic Navigator        [●] live │  ← Header bar (fixed)
├─────────────────────────────────────┤
│ Bước 3 / 7                          │  ← Progress bar (shows only during procedure)
│ ████████████░░░░░░░░░░░░            │    step label: "Điền thông tin cá nhân"
│ Điền thông tin cá nhân              │
├─────────────────────────────────────┤
│                                     │
│  [user bubble]                      │  ← Chat feed (scrollable)
│  Tôi muốn gia hạn hộ chiếu         │
│                                     │
│         [agent bubble]              │
│         Được rồi! Tôi sẽ hướng dẫn │
│         bạn qua 7 bước gia hạn...  │
│                                     │
│         [system bubble]             │
│         ⟳ Đang tìm hiểu quy trình  │
│                                     │
├─────────────────────────────────────┤
│ ┌─────────────────────────────────┐ │  ← Input area (fixed bottom)
│ │ Nhập tin nhắn...                │ │
│ └─────────────────────────────────┘ │
│                        [Gửi →]      │
└─────────────────────────────────────┘
```

**When Handoff is active (replaces input area):**

```
├─────────────────────────────────────┤
│  ⚠ Bước bảo mật                    │  ← HandoffScreen component
│                                     │
│  Vui lòng điền:                     │
│  Số CMND / CCCD của bạn             │
│                                     │
│  Tôi sẽ không xem thông tin này.    │
│                                     │
│       [ ✓ Xong rồi ]               │  ← Only interactive element
└─────────────────────────────────────┘
```

**When Login Handoff is active (full overlay):**

```
┌─────────────────────────────────────┐
│         🔒                          │
│                                     │
│  Đăng nhập vào                      │
│  Cổng Dịch vụ công Quốc Gia        │
│                                     │
│  Vui lòng đăng nhập trên trang web. │
│  Tôi sẽ đợi ở đây.                 │
│                                     │
│  ┌─────────────────────────────┐   │
│  │  ✓ Tôi đã đăng nhập         │   │
│  └─────────────────────────────┘   │
│                                     │
│  Tôi không lưu thông tin đăng nhập. │  ← small footnote
└─────────────────────────────────────┘
```

### 6.2 Overlay Highlight Specification

```css
/* Injected by content script into portal page */

#civic-nav-overlay-container {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;   /* CRITICAL: must not block portal interactions */
  z-index: 2147483647;    /* max z-index */
}

.civic-nav-highlight {
  position: absolute;
  border: 2px solid #4ade80;
  border-radius: 4px;
  pointer-events: none;
  animation: civic-nav-pulse 1.5s ease-in-out infinite;
}

.civic-nav-highlight-label {
  position: absolute;
  top: -32px;
  left: 0;
  background: rgba(0, 0, 0, 0.75);
  color: #4ade80;
  font-size: 13px;
  font-family: system-ui, sans-serif;
  padding: 4px 10px;
  border-radius: 4px;
  white-space: nowrap;
  pointer-events: none;
}

@keyframes civic-nav-pulse {
  0%, 100% {
    box-shadow: 0 0 0 0 rgba(74, 222, 128, 0.4);
  }
  50% {
    box-shadow: 0 0 0 6px rgba(74, 222, 128, 0);
  }
}
```

**Overlay positioning logic (content script):**

```typescript
function injectOverlay(msg: InjectOverlayMessage): void {
  clearOverlay()
  
  let rect: DOMRect | null = null
  
  if (msg.selector) {
    const el = document.querySelector(msg.selector)
    if (el) rect = el.getBoundingClientRect()
  }
  
  if (!rect && msg.bbox) {
    // bbox is in page coordinates from vision model
    // convert to viewport coordinates
    rect = {
      x: msg.bbox.x - window.scrollX,
      y: msg.bbox.y - window.scrollY,
      width: msg.bbox.width,
      height: msg.bbox.height,
    } as DOMRect
  }
  
  if (!rect) return  // Cannot locate element
  
  const container = document.createElement("div")
  container.id = "civic-nav-overlay-container"
  
  const highlight = document.createElement("div")
  highlight.className = "civic-nav-highlight"
  highlight.style.left = `${rect.x}px`
  highlight.style.top = `${rect.y}px`
  highlight.style.width = `${rect.width}px`
  highlight.style.height = `${rect.height}px`
  
  const label = document.createElement("div")
  label.className = "civic-nav-highlight-label"
  label.textContent = msg.label
  
  highlight.appendChild(label)
  container.appendChild(highlight)
  document.body.appendChild(container)
}

function clearOverlay(): void {
  document.getElementById("civic-nav-overlay-container")?.remove()
}
```

### 6.3 Vietnamese Copy — Standard Phrases

These are the fixed Vietnamese strings used across agent messages. Use these exactly — do not let the LLM improvise on system-critical messages.

**Status bar messages (short, shown in status bar only):**

| Key | Vietnamese |
|---|---|
| `status.searching` | Đang tìm hiểu quy trình... |
| `status.planning` | Đang lập kế hoạch hướng dẫn... |
| `status.analyzing` | Đang xem màn hình... |
| `status.verifying` | Đang kiểm tra kết quả... |
| `status.recovering` | Đang điều chỉnh... |
| `status.ready` | Sẵn sàng hỗ trợ |

**Login handoff screen (exact copy):**

```
Title    : Đăng nhập vào Cổng Dịch vụ công Quốc Gia
Body     : Vui lòng đăng nhập bằng tài khoản của bạn trên trang web.
           Tôi sẽ tiếp tục hướng dẫn ngay khi bạn đã đăng nhập xong.
Button   : Tôi đã đăng nhập ✓
Footnote : Tôi không thu thập hoặc lưu trữ thông tin đăng nhập của bạn.
```

**Data handoff screen (templated):**

```
Title    : Bước bảo mật
Body     : Vui lòng điền: {field_description}
           Tôi sẽ không xem hoặc lưu thông tin này.
Button   : Xong rồi ✓
```

**Agent greeting:**

```
Xin chào! Tôi là Civic Navigator, trợ lý giúp bạn thực hiện 
các thủ tục hành chính trên Cổng Dịch vụ công Quốc Gia.

Bạn muốn làm thủ tục gì hôm nay?
```

**Procedure start:**

```
Tôi sẽ hướng dẫn bạn thực hiện {procedure_name_vi}. 
Quy trình gồm {total_steps} bước. Hãy bắt đầu thôi!
```

**Completion message:**

```
✓ Hoàn thành! Bạn đã nộp hồ sơ {procedure_name_vi} thành công.

{completion_details}

Nếu bạn cần làm thêm thủ tục khác, hãy cho tôi biết nhé.
```

---

## 7. Non-Functional Requirements

### 7.1 Performance

| Metric | Target |
|---|---|
| Agent first token latency | < 2 seconds after user message |
| Screenshot capture → analysis → first instruction | < 5 seconds |
| WebSocket connection establishment | < 500ms |
| Overlay injection after backend command | < 100ms |

### 7.2 Reliability

- WebSocket must auto-reconnect if connection drops. Session state is retained for 10 minutes on backend.
- If OpenRouter API returns an error (5xx, rate limit), retry up to 2 times with exponential backoff (1s, 3s), then surface Vietnamese error: `"Có sự cố kết nối. Vui lòng thử lại sau ít phút."`
- If Tavily search fails, agent should attempt to proceed with a generic procedure plan based on LLM knowledge alone, and note: `"Tôi không tìm được hướng dẫn cụ thể — tôi sẽ cố gắng dựa trên kiến thức sẵn có."`

### 7.3 Hackathon Scope Constraints

The following are explicitly OUT OF SCOPE for the hackathon build:

- User authentication / accounts for the Civic Navigator app itself
- Persistence of session history across browser restarts
- Support for mobile browsers
- Support for any portal other than dichvucong.gov.vn
- Multi-language support (Vietnamese only)
- Accessibility features (screen reader support, etc.)
- Production deployment / hosting

---

## 8. Privacy & Security Constraints

These are hard constraints. They are not negotiable and must be respected in all implementations.

```
CONSTRAINT P1: The content script MUST NOT read, log, capture in screenshots,
or transmit any value from a form field that is classified as personal data
(see Section 4.4 for field list).

CONSTRAINT P2: Screenshot capture is DISABLED while session_status = "awaiting_login".
The chrome.tabs.captureVisibleTab call must not be invoked in this state.

CONSTRAINT P3: The backend MUST NOT store screenshots to disk or any persistent
storage. Screenshots exist only in memory during active agent processing and are
discarded immediately after the vision model returns its analysis.

CONSTRAINT P4: No user conversation history, screenshots, or session state
is transmitted to any third party other than:
  - OpenRouter API (LLM inference only, for the current message)
  - Tavily API (search queries only, no user content)

CONSTRAINT P5: OpenRouter API calls for screenshot analysis must send ONLY
the screenshot image and the analysis prompt. They must NOT include
conversation history containing any user-entered data.

CONSTRAINT P6: The Civic Navigator application does not persist any data
beyond the active browser session. All state is in-memory and lost on 
extension reload or backend restart.
```

---

## 9. Scope Boundaries

### 9.1 In Scope

- [x] Chrome Extension (Manifest V3) with sidebar panel (chrome.sidePanel)
- [x] React sidebar UI with chat, progress bar, handoff screens
- [x] Content script for overlay injection on dichvucong.gov.vn
- [x] FastAPI backend with WebSocket endpoint
- [x] LangGraph agent with full state machine (Section 4.2)
- [x] OpenRouter integration for LLM text + vision
- [x] Tavily integration for silent procedure search
- [x] Three-tier action model (Inform / Confirm / Handoff)
- [x] Hard Handoff login flow
- [x] Personal data Handoff flow
- [x] Recovery behavior (up to 3 attempts)
- [x] Procedure: gia hạn hộ chiếu (passport renewal) — primary demo scenario
- [x] Procedure: cấp CCCD gắn chip — secondary scenario if time allows
- [x] Vietnamese-only UI

### 9.2 Out of Scope

- [ ] Autonomous clicking / form filling on behalf of user
- [ ] Any portal other than dichvucong.gov.vn
- [ ] English language support
- [ ] User accounts or persistent history
- [ ] Mobile browser support
- [ ] Production deployment
- [ ] Billing / usage tracking
- [ ] Analytics or telemetry

---

## 10. Glossary

| Term | Definition |
|---|---|
| **DVCQG** | Cổng Dịch vụ công Quốc gia — Vietnam's National Public Service Portal at dichvucong.gov.vn |
| **BCA** | Cổng Dịch vụ công Bộ Công an — Ministry of Public Security portal (out of scope for this build) |
| **CCCD** | Căn cước công dân — Vietnamese national identity card |
| **Content script** | JavaScript injected by Chrome Extension into the portal tab's DOM context |
| **Sidebar panel** | The extension's UI rendered in Chrome's native side panel (chrome.sidePanel API) |
| **Action tier** | Classification of each agent action: Inform (auto), Confirm (wait for user), Handoff (user acts alone) |
| **Hard Handoff** | The login flow where the agent completely stops all observation and waits for user to signal completion |
| **OpenRouter** | API gateway at openrouter.ai providing unified access to multiple LLM providers |
| **LangGraph** | Python library for building stateful, graph-structured AI agents |
| **Tavily** | Search API optimized for AI agent use — returns clean, structured web results |
| **Vision model** | The LLM called with a screenshot image to analyze the current state of the portal page |
| **bbox** | Bounding box — {x, y, width, height} coordinates identifying an element's position on screen |
| **session_id** | UUID generated by the extension identifying one user's active guidance session |
| **procedure_steps** | The structured list of ProcedureStep objects built by the agent from tutorial search results |
| **recovery_attempts** | Counter tracking how many times the agent has tried to recover from an unexpected portal state |

---

```
END OF DOCUMENT
CNV-SRS-001 v1.0.0
```
