import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  Send,
  Plus,
  Train,
  MessageSquare,
  Menu,
  X,
  Trash2,
  LayoutDashboard,
  Package,
  RotateCcw,
} from 'lucide-react';
import { sendChatMessage, resetChatSession } from '../services/api';

interface ChatMessage {
  id: string;
  sender: 'user' | 'bot';
  text: string;
  timestamp: string;
}

interface Conversation {
  id: string;
  title: string;
  sessionPhone: string;
  selectedPackageName?: string | null;
  messages: ChatMessage[];
  updatedAt: string;
}

const STORAGE_KEY = 'irctc_whatsapp_conversations_v1';

const SUGGESTIONS = [
  'Tell me about Goa package',
  'What is the price?',
  'Show Kashi Yatra itinerary',
  'What is included in Kerala tour?',
];

function createNewConversation(): Conversation {
  const uid = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
  return {
    id: uid,
    title: 'New Chat',
    sessionPhone: `web-${uid}`,
    selectedPackageName: null,
    messages: [],
    updatedAt: new Date().toISOString(),
  };
}

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

function renderFormattedText(text: string): React.ReactNode {
  return text.split('\n').map((line, i) => {
    // Support basic WhatsApp *bold* and _italic_ markers
    const parts = line.split(/(\*[^*]+\*|_[^_]+_)/g).map((part, j) => {
      if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
        return (
          <strong key={j} className="font-semibold">
            {part.slice(1, -1)}
          </strong>
        );
      }
      if (part.startsWith('_') && part.endsWith('_') && part.length > 2) {
        return (
          <em key={j} className="italic text-gray-500 text-xs">
            {part.slice(1, -1)}
          </em>
        );
      }
      return part;
    });
    return (
      <React.Fragment key={i}>
        {parts}
        {i < text.split('\n').length - 1 && <br />}
      </React.Fragment>
    );
  });
}

export default function ChatPage() {
  const [conversations, setConversations] = useState<Conversation[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch {
      // ignore storage errors
    }
    return [createNewConversation()];
  });

  const [activeId, setActiveId] = useState<string>(() => conversations[0]?.id || '');
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [mockMode, setMockMode] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const activeConv = conversations.find((c) => c.id === activeId) || conversations[0];

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
    } catch {
      // ignore storage errors
    }
  }, [conversations]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeConv?.messages.length, isTyping]);

  const handleNewChat = () => {
    const fresh = createNewConversation();
    setConversations((prev) => [fresh, ...prev]);
    setActiveId(fresh.id);
    setSidebarOpen(false);
    setErrorBanner(null);
    textareaRef.current?.focus();
  };

  const handleDeleteChat = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const target = conversations.find((c) => c.id === id);
    if (target) {
      resetChatSession(target.sessionPhone).catch(() => {});
    }
    setConversations((prev) => {
      const remaining = prev.filter((c) => c.id !== id);
      if (remaining.length === 0) {
        const fresh = createNewConversation();
        setActiveId(fresh.id);
        return [fresh];
      }
      if (activeId === id) {
        setActiveId(remaining[0].id);
      }
      return remaining;
    });
  };

  const handleResetPackageContext = async () => {
    if (!activeConv) return;
    try {
      await resetChatSession(activeConv.sessionPhone);
      setConversations((prev) =>
        prev.map((c) =>
          c.id === activeConv.id
            ? {
                ...c,
                selectedPackageName: null,
                messages: [
                  ...c.messages,
                  {
                    id: `sys-${Date.now()}`,
                    sender: 'bot',
                    text: 'Package context cleared. Ask me about any IRCTC Tourism package to start fresh!',
                    timestamp: new Date().toISOString(),
                  },
                ],
              }
            : c
        )
      );
    } catch {
      // ignore
    }
  };

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || isTyping || !activeConv) return;

    setErrorBanner(null);
    if (!textOverride) setInput('');

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      sender: 'user',
      text,
      timestamp: new Date().toISOString(),
    };

    const convId = activeConv.id;
    const sessionPhone = activeConv.sessionPhone;

    setConversations((prev) =>
      prev.map((c) =>
        c.id === convId
          ? {
              ...c,
              title: c.messages.length === 0 ? text.slice(0, 36) : c.title,
              messages: [...c.messages, userMsg],
              updatedAt: new Date().toISOString(),
            }
          : c
      )
    );

    setIsTyping(true);
    try {
      const res = await sendChatMessage(sessionPhone, text);
      if (typeof res.mock_mode === 'boolean') {
        setMockMode(res.mock_mode);
      }
      const botMsg: ChatMessage = {
        id: `b-${Date.now()}`,
        sender: 'bot',
        text: res.bot_response,
        timestamp: res.timestamp || new Date().toISOString(),
      };
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? {
                ...c,
                selectedPackageName: res.selected_package_name ?? c.selectedPackageName,
                messages: [...c.messages, botMsg],
                updatedAt: new Date().toISOString(),
              }
            : c
        )
      );
    } catch (err: any) {
      const errText =
        err?.response?.data?.detail ||
        'Unable to reach the IRCTC chatbot backend at http://localhost:8000. Please ensure app.py is running.';
      setErrorBanner(errText);
      const botErrMsg: ChatMessage = {
        id: `e-${Date.now()}`,
        sender: 'bot',
        text: `⚠️ ${errText}`,
        timestamp: new Date().toISOString(),
      };
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId ? { ...c, messages: [...c.messages, botErrMsg] } : c
        )
      );
    } finally {
      setIsTyping(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <div className="flex h-screen bg-[#eae6df] overflow-hidden">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/40 z-20 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Sidebar (Conversations) */}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-30 w-80 bg-white border-r border-gray-200 flex flex-col transform transition-transform duration-200 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
        }`}
      >
        {/* Sidebar Header */}
        <div className="bg-[#075e54] text-white px-4 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-full bg-orange-500 flex items-center justify-center shadow-sm">
              <Train size={18} className="text-white" />
            </div>
            <div>
              <div className="font-semibold text-sm leading-tight">IRCTC Tourism</div>
              <div className="text-[11px] text-emerald-200">WhatsApp AI Support</div>
            </div>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="md:hidden text-white/80 hover:text-white"
            aria-label="Close sidebar"
          >
            <X size={20} />
          </button>
        </div>

        {/* New Chat Button */}
        <div className="p-3 border-b border-gray-100">
          <button
            onClick={handleNewChat}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 bg-[#128c7e] hover:bg-[#0e7266] text-white rounded-lg text-sm font-medium transition-colors shadow-sm"
          >
            <Plus size={16} /> New Chat
          </button>
        </div>

        {/* Conversation List */}
        <div className="flex-1 overflow-y-auto divide-y divide-gray-100">
          {conversations.map((conv) => {
            const isActive = conv.id === activeConv?.id;
            const lastMsg = conv.messages[conv.messages.length - 1];
            return (
              <div
                key={conv.id}
                onClick={() => {
                  setActiveId(conv.id);
                  setSidebarOpen(false);
                }}
                className={`group px-4 py-3 cursor-pointer flex items-start gap-3 transition-colors ${
                  isActive ? 'bg-[#f0f2f5]' : 'hover:bg-gray-50'
                }`}
              >
                <div className="w-10 h-10 rounded-full bg-emerald-100 text-[#075e54] flex items-center justify-center flex-shrink-0 mt-0.5">
                  <MessageSquare size={18} />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-medium text-sm text-gray-900 truncate">{conv.title}</span>
                    <span className="text-[11px] text-gray-400 flex-shrink-0">
                      {formatTime(conv.updatedAt)}
                    </span>
                  </div>
                  <p className="text-xs text-gray-500 truncate mt-0.5">
                    {lastMsg ? lastMsg.text : 'Start asking about IRCTC tours...'}
                  </p>
                  {conv.selectedPackageName && (
                    <span className="inline-block mt-1 text-[10px] bg-blue-50 text-blue-700 px-1.5 py-0.5 rounded font-medium truncate max-w-full">
                      {conv.selectedPackageName}
                    </span>
                  )}
                </div>
                <button
                  onClick={(e) => handleDeleteChat(conv.id, e)}
                  className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-red-500 p-1 transition-opacity"
                  title="Delete conversation"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            );
          })}
        </div>

        {/* Admin Dashboard Link */}
        <div className="p-3 border-t border-gray-200 bg-gray-50">
          <Link
            to="/overview"
            className="flex items-center justify-center gap-2 w-full py-2 px-3 text-xs font-medium text-gray-700 hover:text-blue-700 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <LayoutDashboard size={14} /> Open Admin Dashboard
          </Link>
        </div>
      </aside>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Chat Header */}
        <header className="bg-[#075e54] text-white px-4 py-3 flex items-center justify-between shadow-sm">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setSidebarOpen(true)}
              className="md:hidden text-white/90 hover:text-white"
              aria-label="Open conversations"
            >
              <Menu size={22} />
            </button>
            <div className="w-9 h-9 rounded-full bg-white/15 flex items-center justify-center flex-shrink-0">
              <Train size={18} />
            </div>
            <div className="min-w-0">
              <div className="font-semibold text-sm truncate flex items-center gap-2">
                IRCTC Tourism Assistant
                {mockMode && (
                  <span className="text-[10px] bg-amber-400/20 text-amber-200 border border-amber-300/30 px-2 py-0.5 rounded-full font-medium">
                    Mock Mode
                  </span>
                )}
              </div>
              <div className="text-xs text-emerald-200 truncate">
                {isTyping
                  ? 'typing...'
                  : activeConv?.selectedPackageName
                  ? `Active package: ${activeConv.selectedPackageName}`
                  : 'Online · Ask about packages, prices, itineraries & policies'}
              </div>
            </div>
          </div>

          {activeConv?.selectedPackageName && (
            <button
              onClick={handleResetPackageContext}
              className="inline-flex items-center gap-1.5 text-xs bg-white/10 hover:bg-white/20 px-2.5 py-1.5 rounded-lg transition-colors flex-shrink-0"
              title="Switch package"
            >
              <RotateCcw size={13} /> Switch Package
            </button>
          )}
        </header>

        {errorBanner && (
          <div className="bg-red-50 border-b border-red-200 px-4 py-2 text-xs text-red-700">
            {errorBanner}
          </div>
        )}

        {/* Messages Container */}
        <div
          className="flex-1 overflow-y-auto px-4 md:px-10 py-6 space-y-3"
          style={{
            backgroundImage:
              'radial-gradient(rgba(0,0,0,0.04) 1px, transparent 1px)',
            backgroundSize: '20px 20px',
          }}
        >
          {activeConv?.messages.length === 0 ? (
            <div className="max-w-xl mx-auto mt-8 bg-white/95 rounded-2xl p-6 shadow-sm border border-gray-200 text-center">
              <div className="w-12 h-12 rounded-full bg-emerald-100 text-[#075e54] flex items-center justify-center mx-auto mb-3">
                <Package size={24} />
              </div>
              <h2 className="text-lg font-semibold text-gray-900">
                Welcome to IRCTC Tourism AI Assistant
              </h2>
              <p className="text-sm text-gray-600 mt-1">
                Ask about tour packages, pricing, day-wise itineraries, hotels, trains, inclusions, or cancellation rules.
              </p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    onClick={() => sendMessage(s)}
                    className="text-xs bg-emerald-50 hover:bg-emerald-100 text-[#075e54] border border-emerald-200 px-3 py-1.5 rounded-full transition-colors font-medium"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            activeConv?.messages.map((msg) => {
              const isUser = msg.sender === 'user';
              return (
                <div
                  key={msg.id}
                  className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[82%] md:max-w-[68%] rounded-xl px-3.5 py-2.5 shadow-sm text-sm leading-relaxed ${
                      isUser
                        ? 'bg-[#d9fdd3] text-gray-900 rounded-tr-none'
                        : 'bg-white text-gray-800 rounded-tl-none border border-gray-100'
                    }`}
                  >
                    <div className="break-words">{renderFormattedText(msg.text)}</div>
                    <div className="text-[10px] text-gray-400 text-right mt-1">
                      {formatTime(msg.timestamp)}
                    </div>
                  </div>
                </div>
              );
            })
          )}

          {/* Typing Indicator */}
          {isTyping && (
            <div className="flex justify-start">
              <div className="bg-white border border-gray-100 rounded-xl rounded-tl-none px-4 py-3 shadow-sm flex items-center gap-1.5">
                <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce [animation-delay:-0.3s]" />
                <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce [animation-delay:-0.15s]" />
                <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Message Input Bar */}
        <footer className="bg-[#f0f2f5] px-4 py-3 border-t border-gray-200">
          <div className="max-w-4xl mx-auto flex items-end gap-2.5">
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Type a message (Enter to send, Shift+Enter for new line)..."
              className="flex-1 resize-none bg-white border border-gray-300 rounded-2xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#128c7e] max-h-32"
            />
            <button
              onClick={() => sendMessage()}
              disabled={!input.trim() || isTyping}
              aria-label="Send message"
              className="w-10 h-10 rounded-full bg-[#128c7e] hover:bg-[#075e54] disabled:opacity-40 text-white flex items-center justify-center transition-colors flex-shrink-0 shadow-sm"
            >
              <Send size={18} />
            </button>
          </div>
        </footer>
      </div>
    </div>
  );
}
