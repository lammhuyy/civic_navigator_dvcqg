import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useMemo, useRef, useState } from "react";
import { ChatFeed } from "./ChatFeed";
import { ProgressBar } from "./ProgressBar";
import { HandoffScreen } from "./HandoffScreen";
import { useWebSocket } from "./useWebSocket";
const BACKEND_WS_URL = "ws://localhost:8000";
// Demo prototype: deterministic scripted flow for recording.
// We still connect to the backend WebSocket for realism (status), but the chat flow below is hardcoded.
const DEMO_MODE = true;
// Demo timing knobs (ms). Keep deterministic for recording.
// Tuned to feel like real API + network latency.
const DEMO_MESSAGE_TRIGGER_DELAY_MS = 1600;
const DEMO_BUTTON_TRIGGER_DELAY_MS = 1300;
const DEMO_URL_TRIGGER_DELAY_MS = 2200;
const DEMO_SEARCH_DELAY_MS = 3200;
const DEMO_SCREENSCAN_DELAY_MS = 3600;
const DEMO_STREAM_MS = 950;
function normalizeUserText(s) {
    // Make scripted matching less brittle: ignore trailing punctuation and extra whitespace.
    return s
        .trim()
        .toLowerCase()
        .replace(/[\s\u00A0]+/g, " ")
        .replace(/[.!?…。，,;:]+$/g, "");
}
function id() {
    return crypto.randomUUID();
}
export function Panel() {
    const { send, setOnMessage, status } = useWebSocket(BACKEND_WS_URL);
    const [messages, setMessages] = useState([]);
    const [input, setInput] = useState("");
    const [step, setStep] = useState({ current: 0, total: 0, label: "", tier: "inform" });
    const [overlayLabel, setOverlayLabel] = useState(null);
    const [handoff, setHandoff] = useState(null);
    const composingAssistantId = useRef(null);
    const demo = useRef({ stage: "idle", urlTriggered: false });
    function pushMessage(role, text) {
        setMessages((prev) => [...prev, { id: id(), role, text }]);
    }
    function setDemoStep(next) {
        setStep(next);
    }
    async function sleep(ms) {
        await new Promise((r) => setTimeout(r, ms));
    }
    // Streaming-ish emit for assistant text.
    async function emitAssistant(text, opts) {
        const streamMs = opts?.streamMs ?? DEMO_STREAM_MS;
        const parts = text.split(" ");
        const mid = id();
        setMessages((prev) => [...prev, { id: mid, role: "assistant", text: "" }]);
        const per = Math.max(10, Math.floor(streamMs / Math.max(1, parts.length)));
        for (let i = 0; i < parts.length; i++) {
            const token = parts[i] + (i === parts.length - 1 ? "" : " ");
            setMessages((prev) => {
                const idx = prev.findIndex((x) => x.id === mid);
                if (idx === -1)
                    return prev;
                const next = prev.slice();
                next[idx] = { ...next[idx], text: next[idx].text + token };
                return next;
            });
            await sleep(per);
        }
    }
    async function demoHandleUserMessage(txtRaw) {
        const normalized = normalizeUserText(txtRaw);
        const st = demo.current.stage;
        const isLoginConfirmedText = normalized === "ok, tôi đã đăng nhập xong" ||
            normalized === "ok tôi đã đăng nhập xong" ||
            normalized === "tôi đã đăng nhập" ||
            normalized === "tôi đã đăng nhập xong" ||
            normalized === "đã đăng nhập" ||
            normalized === "đã đăng nhập xong";
        // Allow the user to either click the login handoff button (preferred) or type the confirmation message.
        if (isLoginConfirmedText &&
            (st === "awaiting_login_button" || st === "waiting_login_url" || st === "after_user_found_results" || handoff === "login")) {
            demo.current.urlTriggered = true;
            setHandoff(null);
            demo.current.stage = "after_login_confirmed";
            setDemoStep({ current: 3, total: 7, label: "Chọn địa chỉ", tier: "inform" });
            await emitAssistant('Cảm ơn bạn, tôi đã quay trở lại. Ở bước này, bạn hãy chọn địa chỉ nơi bạn đang ở từ các mục trên màn hình, sau đó kéo xuống và nhấn "Đồng ý và tiếp tục".');
            return;
        }
        // If we just instructed "Nộp trực tuyến", the next user message indicates they moved on.
        if (st === "after_user_found_results" && normalized === "xong rồi") {
            demo.current.stage = "waiting_login_url";
            // URL trigger will take over when the tab actually navigates to the auth domains.
            return;
        }
        // Stage 0: user starts the procedure.
        if (st === "idle" && normalized === "tôi muốn đăng ký tạm trú") {
            demo.current.stage = "after_user_start";
            setDemoStep({ current: 1, total: 7, label: "Bắt đầu", tier: "inform" });
            await emitAssistant("Chào bạn! Tôi là Civic Navigator, trợ lý giúp bạn thực hiện các thủ tục hành chính trên Cổng Dịch vụ công Quốc Gia. Tôi sẽ hướng dẫn bạn thực hiện thủ tục Đăng ký tạm trú.");
            pushMessage("system", "Đang tìm hiểu quy trình...");
            // Simulate Search API delay (no real call)
            await sleep(DEMO_SEARCH_DELAY_MS);
            await emitAssistant('Đầu tiên, bạn hãy nhập từ khóa "Tạm trú" vào ô tìm kiếm ở giữa trang nhé.');
            return;
        }
        // Stage 1: user says they found results.
        if (st === "after_user_start" && normalized === "tôi thấy kết quả rồi") {
            demo.current.stage = "after_user_found_results";
            setDemoStep({ current: 2, total: 7, label: "Mở Nộp trực tuyến", tier: "confirm" });
            await emitAssistant('Tuyệt vời! Bây giờ, bạn hãy nhấn vào nút "Nộp trực tuyến" nằm ngay bên cạnh kết quả Đăng ký tạm trú để bắt đầu làm hồ sơ. Nhắn cho tôi hoặc bấm "Xong rồi" khi bạn đã chuyển trang nhé.');
            return;
        }
        // Login handoff is URL-triggered automatically; user message here is just ignored.
        if (st === "waiting_login_url") {
            return;
        }
        // After login confirmed: address selection instruction.
        if (st === "after_login_confirmed") {
            // Next expected user message is "Nhiều thông tin quá." but allow anything.
            if (normalized === "nhiều thông tin quá") {
                demo.current.stage = "after_user_many_info";
                setDemoStep({ current: 4, total: 7, label: "Lấy thông tin", tier: "inform" });
                await emitAssistant('Đừng lo nhé! Thay vì nhập tay, bạn hãy nhấn vào nút "Lấy thông tin từ Cơ sở dữ liệu dân cư". Các thông tin cá nhân của bạn sẽ được hệ thống tự động điền một cách chính xác.');
            }
            return;
        }
        // If user is at the "Hồ sơ đính kèm" step, accept clicking the Done button too.
        if (st === "after_user_autofilled" && normalized === "xong rồi") {
            // They should say "Tôi đã tải ảnh xong." per script, but allow the button as a fallback.
            demo.current.stage = "after_user_uploaded";
            setDemoStep({ current: 6, total: 7, label: "Ghi và gửi", tier: "inform" });
            await emitAssistant('Chúng ta sắp hoàn thành rồi. Cuối cùng, bạn chỉ cần kiểm tra lại một lượt các thông tin đã điền. Nếu mọi thứ đã chính xác, hãy nhấn nút "Ghi và gửi hồ sơ" ở cuối trang.');
            return;
        }
        // Attachment step: user can also state they have nothing to upload.
        if (st === "after_user_autofilled" && normalized === "tôi không có tài liệu cần tải") {
            demo.current.stage = "after_user_uploaded";
            setDemoStep({ current: 6, total: 7, label: "Ghi và gửi", tier: "inform" });
            await emitAssistant('Chúng ta sắp hoàn thành rồi. Cuối cùng, bạn chỉ cần kiểm tra lại một lượt các thông tin đã điền. Nếu mọi thứ đã chính xác, hãy nhấn nút "Ghi và gửi hồ sơ" ở cuối trang.');
            return;
        }
        // After user says autofilled.
        if (st === "after_user_many_info" && normalized === "các ô đã tự điền rồi, tiếp theo làm gì") {
            demo.current.stage = "after_user_autofilled";
            setDemoStep({ current: 5, total: 7, label: "Hồ sơ đính kèm", tier: "confirm" });
            await emitAssistant('Rất nhanh chóng! Bây giờ bạn hãy cuộn xuống phần "Hồ sơ đính kèm". Nhấn vào nút "Chọn tệp" để tải các tài liệu tương ứng của bạn lên nhé. Nhấn "Xong rồi" khi bạn đã tải xong.');
            return;
        }
        // Note: demo script no longer uses "Tôi đã tải ảnh xong".
        // After user says sent successfully.
        if (st === "after_user_uploaded" && normalized === "đã gửi thành công") {
            demo.current.stage = "after_user_sent_success";
            setDemoStep({ current: 7, total: 7, label: "Xác nhận nộp", tier: "inform" });
            pushMessage("system", "Đang quét màn hình …");
            // Simulate screenshot + LLM check delay (no real call)
            await sleep(DEMO_SCREENSCAN_DELAY_MS);
            await emitAssistant('Để tôi kiểm tra lại. Trang có vẻ hơi khác so với dự kiến. Dường như bạn vẫn chưa hoàn thành việc nộp hồ sơ, bạn kiểm tra xem mình đã nhấn trúng nút "Ghi và gửi hồ sơ" chưa nhé?');
            return;
        }
    }
    const visibleStepLabel = useMemo(() => (step.label ? step.label : null), [step.label]);
    // Hide backend token streaming in demo mode.
    useEffect(() => {
        if (!DEMO_MODE)
            return;
        composingAssistantId.current = null;
    }, []);
    useEffect(() => {
        const handler = (ev) => {
            const detail = ev.detail;
            // Map login handoff to the script: user presses "Tôi đã đăng nhập".
            if (detail?.variant === "login") {
                setMessages((prev) => [...prev, { id: id(), role: "user", text: "Tôi đã đăng nhập xong." }]);
                if (DEMO_MODE) {
                    // Simulate message-triggered transition with delay.
                    (async () => {
                        await sleep(DEMO_MESSAGE_TRIGGER_DELAY_MS);
                        setHandoff(null);
                        demo.current.stage = "after_login_confirmed";
                        setDemoStep({ current: 3, total: 7, label: "Chọn địa chỉ", tier: "inform" });
                        await emitAssistant('Cảm ơn bạn, tôi đã quay trở lại. Ở bước này, bạn hãy chọn địa chỉ nơi bạn đang ở từ các mục trên màn hình, sau đó kéo xuống và nhấn "Đồng ý và tiếp tục".');
                    })();
                }
                else {
                    send({ type: "user_done" });
                }
                return;
            }
            // Default behavior: existing "Xong rồi".
            setMessages((prev) => [...prev, { id: id(), role: "user", text: "Xong rồi" }]);
            send({ type: "user_done" });
        };
        window.addEventListener("handoff_done", handler);
        return () => window.removeEventListener("handoff_done", handler);
    }, [send]);
    useEffect(() => {
        if (!DEMO_MODE)
            return;
        // Ensure the scripted flow starts exactly at the first user message.
        demo.current.stage = "idle";
        demo.current.urlTriggered = false;
        // URL trigger: when navigating to the SSO/auth domains, auto-start login handoff.
        const maybeTrigger = async () => {
            if (demo.current.urlTriggered)
                return;
            const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
            const url = tab?.url ?? "";
            if (!url)
                return;
            const isLoginDomain = url.startsWith("https://xacthuc.dichvucong.gov.vn/") || url.startsWith("https://sso.dancuquocgia.gov.vn/");
            if (!isLoginDomain)
                return;
            // Trigger after we instructed to click "Nộp trực tuyến" (with or without the user pressing "Xong rồi").
            if (demo.current.stage !== "after_user_found_results" && demo.current.stage !== "waiting_login_url")
                return;
            demo.current.urlTriggered = true;
            demo.current.stage = "awaiting_login_button";
            setHandoff("login");
            setDemoStep({ current: 3, total: 7, label: "Đăng nhập", tier: "handoff" });
            // Simulate page load + agent reaction (no real call)
            await sleep(DEMO_URL_TRIGGER_DELAY_MS);
            await emitAssistant('Hệ thống yêu cầu đăng nhập. Để đảm bảo an toàn tuyệt đối cho tài khoản của bạn, tôi sẽ tạm dừng xem màn hình ngay bây giờ. Bạn vui lòng tự đăng nhập trên trang web nhé. Khi nào vào được bên trong, hãy bấm "Tôi đã đăng nhập" trên màn hình để chúng ta tiếp tục.');
        };
        // Poll active tab URL while demo is in progress.
        const t = window.setInterval(() => {
            void maybeTrigger();
        }, 600);
        return () => window.clearInterval(t);
    }, []);
    useEffect(() => {
        setOnMessage(async (m) => {
            if (DEMO_MODE) {
                // Demo mode: ignore backend agent messages; keep connection status only.
                if (m.type === "system_status") {
                    setMessages((prev) => [...prev, { id: id(), role: "system", text: m.text }]);
                }
                return;
            }
            if (m.type === "system_status") {
                setMessages((prev) => [...prev, { id: id(), role: "system", text: m.text }]);
                return;
            }
            if (m.type === "step_update") {
                setStep({ current: m.current_step, total: m.total_steps, label: m.step_label, tier: m.action_tier });
                return;
            }
            if (m.type === "agent_token") {
                setMessages((prev) => {
                    const mid = composingAssistantId.current ?? id();
                    composingAssistantId.current = mid;
                    const existingIndex = prev.findIndex((x) => x.id === mid);
                    if (existingIndex === -1) {
                        return [...prev, { id: mid, role: "assistant", text: m.token }];
                    }
                    const next = prev.slice();
                    next[existingIndex] = { ...next[existingIndex], text: next[existingIndex].text + m.token };
                    return next;
                });
                return;
            }
            if (m.type === "agent_message_end") {
                composingAssistantId.current = null;
                return;
            }
            if (m.type === "request_screenshot") {
                const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
                if (!tab?.id)
                    return;
                chrome.runtime.sendMessage({ type: "capture_screenshot", tabId: tab.id }, (resp) => {
                    if (!resp?.ok)
                        return;
                    send({ type: "screenshot", data: resp.data, width: resp.width, height: resp.height, url: tab.url ?? "" });
                });
                return;
            }
            if (m.type === "inject_overlay") {
                setOverlayLabel(m.label);
                const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
                if (!tab?.id)
                    return;
                chrome.tabs.sendMessage(tab.id, { type: "inject_overlay", selector: m.selector, bbox: m.bbox, label: m.label });
                return;
            }
            if (m.type === "clear_overlay") {
                setOverlayLabel(null);
                const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
                if (!tab?.id)
                    return;
                chrome.tabs.sendMessage(tab.id, { type: "clear_overlay" });
                return;
            }
            if (m.type === "handoff_start") {
                setHandoff("data");
                return;
            }
            if (m.type === "handoff_end") {
                setHandoff(null);
                return;
            }
            if (m.type === "login_handoff_start") {
                setHandoff("login");
                return;
            }
            if (m.type === "login_handoff_end") {
                setHandoff(null);
                return;
            }
            if (m.type === "procedure_complete") {
                setMessages((prev) => [...prev, { id: id(), role: "system", text: "Hoàn tất phiên hướng dẫn." }]);
                return;
            }
            if (m.type === "ui_sync_check") {
                send({ type: "ui_sync_response", visible_step_label: visibleStepLabel, overlay_label: overlayLabel });
                return;
            }
        });
    }, [send, setOnMessage, overlayLabel, visibleStepLabel]);
    const showDone = step.tier === "confirm" || step.tier === "handoff";
    return (_jsxs("div", { className: "h-screen flex flex-col relative bg-white", children: [_jsx(ProgressBar, { current: step.current, total: step.total, label: step.label, tier: step.tier }), _jsxs("div", { className: "px-4 py-1.5 text-xs bg-emerald-50 text-emerald-600 border-b border-emerald-100 font-medium flex items-center gap-1.5", children: [_jsx("span", { className: "inline-block w-1.5 h-1.5 rounded-full bg-emerald-400" }), status] }), _jsx(ChatFeed, { messages: messages }), _jsxs("div", { className: "p-4 bg-white border-t border-slate-200 shadow-[0_-1px_4px_rgba(0,0,0,0.04)]", children: [_jsxs("form", { className: "flex gap-2 items-end", onSubmit: (e) => {
                            e.preventDefault();
                            const txt = input.trim();
                            if (!txt)
                                return;
                            setMessages((prev) => [...prev, { id: id(), role: "user", text: txt }]);
                            if (DEMO_MODE) {
                                // Simulate message-triggered transition with a realistic delay.
                                void (async () => {
                                    await sleep(DEMO_MESSAGE_TRIGGER_DELAY_MS);
                                    await demoHandleUserMessage(txt);
                                })();
                            }
                            else {
                                send({ type: "user_message", text: txt });
                            }
                            setInput("");
                        }, children: [_jsx("input", { className: "flex-1 rounded-xl bg-slate-50 border border-slate-200 px-4 py-2.5 text-sm text-slate-800 placeholder-slate-400 outline-none focus:border-emerald-400 focus:ring-2 focus:ring-emerald-100 transition-all", value: input, onChange: (e) => setInput(e.target.value), placeholder: "Nh\u1EADp y\u00EAu c\u1EA7u c\u1EE7a b\u1EA1n..." }), showDone ? (_jsx("button", { type: "button", className: "rounded-xl bg-emerald-500 hover:bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors whitespace-nowrap", onClick: () => {
                                    setMessages((prev) => [...prev, { id: id(), role: "user", text: "Xong rồi" }]);
                                    if (DEMO_MODE) {
                                        // For this scripted demo, the "Xong rồi" button is just a normal user message.
                                        void (async () => {
                                            await sleep(DEMO_BUTTON_TRIGGER_DELAY_MS);
                                            await demoHandleUserMessage("Xong rồi");
                                        })();
                                    }
                                    else {
                                        send({ type: "user_done" });
                                    }
                                }, children: "Xong r\u1ED3i" })) : null, _jsx("button", { type: "submit", className: "rounded-xl bg-slate-100 hover:bg-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors", children: _jsxs("svg", { width: "16", height: "16", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2", strokeLinecap: "round", strokeLinejoin: "round", children: [_jsx("line", { x1: "22", y1: "2", x2: "11", y2: "13" }), _jsx("polygon", { points: "22 2 15 22 11 13 2 9 22 2" })] }) })] }), _jsx("div", { className: "text-[11px] text-slate-400 mt-2 leading-relaxed", children: "B\u1EA1n lu\u00F4n c\u00F3 th\u1EC3 g\u00F5 c\u00E2u h\u1ECFi ho\u1EB7c \u0111i\u1EC1u ch\u1EC9nh, k\u1EC3 c\u1EA3 khi \u0111ang ch\u1EDD tr\u1EA3 l\u1EDDi." })] }), handoff ? _jsx(HandoffScreen, { variant: handoff }) : null] }));
}
