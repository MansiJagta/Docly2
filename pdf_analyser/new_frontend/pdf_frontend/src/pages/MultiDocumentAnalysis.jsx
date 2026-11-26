import { useState, useRef, useEffect } from "react";
import { useLocation, Link } from "react-router-dom";
import { FileText, ArrowLeft, Send, Bot, User, Sparkles, RefreshCw, Download, ChevronDown, Zap, Loader2 } from "lucide-react";
import { cn } from "../utils/cn";
import { motion, AnimatePresence } from "framer-motion";
import { jsPDF } from "jspdf";
import { useDocuments } from "../context/DocumentsContext";
import { getDocumentSummary, askQuestion, resetChat } from "../api/documents";

export default function MultiDocumentAnalysis() {
    const location = useLocation();
    const { documents, refreshDocuments, startPolling } = useDocuments();
    
    // Get document ids passed from upload redirect
    const documentIds = location.state?.documentIds || [];
    
    // Normalise status string from backend values to UI values
    const normaliseStatus = (s) => {
        if (s === "completed" || s === "processed") return "processed";
        if (s === "failed" || s === "error") return "error";
        return s; // "processing", "uploaded", etc.
    };

    // Map IDs to actual documents, or fallback to temporary uploads list
    const analysisDocs = documents.length > 0 && documentIds.length > 0
        ? documents.filter(d => documentIds.includes(d.id))
        : (location.state?.uploadedDocuments || []).map(d => ({
            id: d.id,
            name: d.filename || d.name,
            filename: d.filename || d.name,
            status: normaliseStatus(d.status),
            size: d.size_kb ? `${d.size_kb} KB` : "—",
        }));

    const [selectedDocIndex, setSelectedDocIndex] = useState(0);
    const [messages, setMessages] = useState([]);
    const [input, setInput] = useState("");
    const [isTyping, setIsTyping] = useState(false);
    // Persona is locked to what was chosen at upload — read-only in this view
    const personaId = (location.state?.persona || "executive").toLowerCase();
    const personaName = personaId.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
    const persona = { id: personaId, name: personaName };
    const [isDropdownOpen, setIsDropdownOpen] = useState(false);
    
    const [summary, setSummary] = useState("Loading summary...");
    const [loadingSummary, setLoadingSummary] = useState(false);
    const [summaryError, setSummaryError] = useState(null);

    const scrollRef = useRef(null);
    const dropdownRef = useRef(null);

    const selectedDoc = analysisDocs[selectedDocIndex];

    // On mount: refresh document list and start polling if docs are still processing
    useEffect(() => {
        refreshDocuments();
    }, [refreshDocuments]);

    useEffect(() => {
        const anyProcessing = analysisDocs.some(
            d => d.status === "processing" || d.status === "uploaded"
        );
        if (anyProcessing) startPolling();
    }, [analysisDocs, startPolling]);

    // Initialize with welcome message
    useEffect(() => {
        if (analysisDocs.length > 0 && messages.length === 0) {
            const welcomeMsg = {
                id: Date.now(),
                role: "ai",
                content: `Hello! I'm ready to answer questions about your ${analysisDocs.length} uploaded document${analysisDocs.length > 1 ? 's' : ''}. Select a document from the dropdown to ask questions about it.`
            };
            setMessages([welcomeMsg]);
        }
    }, [analysisDocs.length]);

    // Fetch summary — retries every 4 s while the document is still processing
    useEffect(() => {
        if (!selectedDoc) return;
        let isCurrent = true;
        let retryTimer = null;

        const fetchSummary = async () => {
            setLoadingSummary(true);
            setSummaryError(null);
            try {
                const res = await getDocumentSummary(selectedDoc.id, persona.id);
                if (!isCurrent) return;
                // If still processing, show interim message and retry
                if (res.status === "processing" || res.status === "uploaded") {
                    setSummary("⏳ Document is still processing. Summary will appear shortly...");
                    retryTimer = setTimeout(fetchSummary, 4000);
                } else {
                    setSummary(res.summary || "No summary available.");
                    setLoadingSummary(false);
                }
            } catch (err) {
                if (isCurrent) {
                    setSummaryError(err.message);
                    setLoadingSummary(false);
                }
            }
        };

        fetchSummary();
        return () => {
            isCurrent = false;
            if (retryTimer) clearTimeout(retryTimer);
        };
    }, [selectedDoc?.id, persona.id]);

    // Close dropdown when clicking outside
    useEffect(() => {
        const handleClickOutside = (event) => {
            if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
                setIsDropdownOpen(false);
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages, isTyping]);

    const handleSend = async (e) => {
        e.preventDefault();
        if (!input.trim() || !selectedDoc || isTyping) return;

        const userMsg = { 
            id: Date.now(), 
            role: "user", 
            content: input,
            documentName: selectedDoc.name
        };
        setMessages(prev => [...prev, userMsg]);
        setInput("");
        setIsTyping(true);

        const aiMessageId = Date.now() + 1;
        const aiMsgPlaceholder = {
            id: aiMessageId,
            role: "ai",
            content: "",
            documentName: selectedDoc.name
        };
        setMessages(prev => [...prev, aiMsgPlaceholder]);

        try {
            await askQuestion(
                selectedDoc.id,
                input,
                persona.id,
                (token) => {
                    setMessages(prev =>
                        prev.map(msg =>
                            msg.id === aiMessageId
                                ? { ...msg, content: msg.content + token }
                                : msg
                        )
                    );
                }
            );
        } catch (err) {
            setMessages(prev =>
                prev.map(msg =>
                    msg.id === aiMessageId
                        ? { ...msg, content: `Error: ${err.message}` }
                        : msg
                )
            );
        } finally {
            setIsTyping(false);
        }
    };

    const handleClearChat = async () => {
        if (!selectedDoc) return;
        try {
            await resetChat(selectedDoc.id);
        } catch (_) {}
        setMessages([
            { id: Date.now(), role: "ai", content: `Hello! I've reset the chat memory. Ask me anything about **${selectedDoc.name}**.` }
        ]);
    };

    // Download Summary — reads exclusively from the `summary` state (left panel)
    const handleExportSummary = () => {
        const docPDF = new jsPDF();
        const pageHeight = docPDF.internal.pageSize.getHeight();
        const margin = 10;
        const lineHeight = 7;
        const maxWidth = 190;

        docPDF.setFontSize(16);
        docPDF.text(`AI Summary Report`, margin, 15);
        docPDF.setFontSize(11);
        docPDF.text(`Document: ${selectedDoc?.name || 'N/A'}`, margin, 24);
        docPDF.text(`Persona: ${persona.name}`, margin, 31);

        docPDF.setFontSize(10);
        let y = 42;
        const lines = docPDF.splitTextToSize(summary || "No summary available.", maxWidth);
        lines.forEach((line) => {
            if (y + lineHeight > pageHeight - margin) {
                docPDF.addPage();
                y = margin + lineHeight;
            }
            docPDF.text(line, margin, y);
            y += lineHeight;
        });

        docPDF.save(`${selectedDoc?.name || 'summary'}_summary.pdf`);
    };

    // Download Q&A — reads exclusively from the `messages` chat state (right panel)
    const handleExportPDF = () => {
        const docPDF = new jsPDF();
        docPDF.setFontSize(16);
        docPDF.text(`Multi-Document Q&A Report`, 10, 10);
        docPDF.setFontSize(12);
        docPDF.text(`Persona: ${persona.name}`, 10, 20);
        docPDF.text(`Documents: ${analysisDocs.map(f => f.name).join(', ')}`, 10, 30, { maxWidth: 180 });

        let y = 45;
        messages.forEach((msg) => {
            const role = msg.role === 'ai' ? 'AI' : 'User';
            const docInfo = msg.documentName ? ` [${msg.documentName}]` : '';
            const text = `${role}${docInfo}: ${msg.content}`;
            const splitText = docPDF.splitTextToSize(text, 180);
            if (y + splitText.length * 7 > docPDF.internal.pageSize.getHeight() - 10) {
                docPDF.addPage();
                y = 15;
            }
            docPDF.text(splitText, 10, y);
            y += (splitText.length * 7) + 5;
        });

        docPDF.save(`multi_document_qa.pdf`);
    };

    if (analysisDocs.length === 0) {
        return (
            <div className="flex flex-col items-center justify-center min-h-[60vh] space-y-4">
                <p className="text-slate-400">No documents uploaded.</p>
                <Link to="/upload">
                    <button className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-500">
                        Go to Upload
                    </button>
                </Link>
            </div>
        );
    }

    return (
        <div className="h-[calc(100vh-6rem)] md:h-[calc(100vh-5rem)] flex flex-col w-full max-w-[1600px] mx-auto animate-fade-in">
            {/* Top Navigation Bar */}
            <div className="flex items-center justify-between pb-4 px-2">
                <Link to="/upload" className="flex items-center text-sm text-slate-400 hover:text-white transition-colors group">
                    <ArrowLeft className="w-4 h-4 mr-2 group-hover:-translate-x-1 transition-transform" />
                    Back to Upload
                </Link>
            </div>

            <div className="flex-1 grid lg:grid-cols-12 gap-6 min-h-0">
                {/* LEFT PANEL: Document Summary */}
                <div className="lg:col-span-5 flex flex-col gap-6 overflow-y-auto pr-2 custom-scrollbar">
                    {/* Document Selector Dropdown */}
                    <div className="bg-[#181b21] border border-white/5 rounded-2xl p-4">
                        <div className="relative" ref={dropdownRef}>
                            <button
                                onClick={() => setIsDropdownOpen(!isDropdownOpen)}
                                className="w-full flex items-center justify-between p-3 bg-black/40 border border-white/10 rounded-xl text-white hover:bg-white/5 transition-colors"
                            >
                                <div className="flex items-center space-x-3">
                                    <FileText className="w-4 h-4 text-blue-400" />
                                    <span className="text-sm font-medium truncate">
                                        {selectedDoc ? selectedDoc.name : 'Select a document'}
                                    </span>
                                </div>
                                <ChevronDown className={cn("w-4 h-4 transition-transform", isDropdownOpen && "rotate-180")} />
                            </button>

                            <AnimatePresence>
                                {isDropdownOpen && (
                                    <motion.div
                                        initial={{ opacity: 0, y: -10 }}
                                        animate={{ opacity: 1, y: 0 }}
                                        exit={{ opacity: 0, y: -10 }}
                                        className="absolute z-50 w-full mt-2 bg-[#22262e] border border-white/10 rounded-xl shadow-2xl overflow-hidden"
                                    >
                                        {analysisDocs.map((file, index) => (
                                            <button
                                                key={`${file.name}-${index}`}
                                                onClick={() => {
                                                    setSelectedDocIndex(index);
                                                    setIsDropdownOpen(false);
                                                }}
                                                className={cn(
                                                    "w-full flex items-center space-x-3 p-3 text-left hover:bg-white/5 transition-colors",
                                                    index === selectedDocIndex && "bg-blue-500/10 border-l-2 border-blue-500"
                                                )}
                                            >
                                                <FileText className="w-4 h-4 text-blue-400 flex-shrink-0" />
                                                <div className="flex-1 min-w-0">
                                                    <p className="text-sm font-medium text-white truncate">{file.name}</p>
                                                    <p className="text-xs text-slate-500">{file.size}</p>
                                                </div>
                                                {index === selectedDocIndex && (
                                                    <div className="w-2 h-2 rounded-full bg-blue-400 flex-shrink-0" />
                                                )}
                                            </button>
                                        ))}
                                    </motion.div>
                                )}
                            </AnimatePresence>
                        </div>
                    </div>

                    {/* Header Info */}
                    {selectedDoc && (
                        <>
                            <div className="bg-[#181b21] border border-white/5 rounded-2xl p-6">
                                <div className="flex items-center gap-4 mb-6">
                                    <div className="w-12 h-12 rounded-xl bg-[#22262e] flex items-center justify-center text-white border border-white/5">
                                        <FileText className="w-6 h-6" />
                                    </div>
                                    <div>
                                        <h1 className="text-xl font-bold text-white leading-tight truncate max-w-[220px]" title={selectedDoc.name}>{selectedDoc.name}</h1>
                                        <p className="text-xs text-slate-500 mt-1">
                                            {selectedDoc.size} • {selectedDoc.date || new Date().toLocaleDateString()}
                                        </p>
                                    </div>
                                </div>

                                <div className="grid grid-cols-2 gap-3">
                                    <div className="p-3 bg-white/5 rounded-lg border border-white/5">
                                        <span className="text-xs text-slate-500 block mb-1">Status</span>
                                        <span className={cn(
                                            "text-xs font-medium flex items-center",
                                            selectedDoc.status === "processed" ? "text-emerald-400" :
                                            selectedDoc.status === "processing" ? "text-amber-400 animate-pulse" : "text-red-400"
                                        )}>
                                            <span className={cn(
                                                "w-1.5 h-1.5 rounded-full mr-2",
                                                selectedDoc.status === "processed" ? "bg-emerald-400" :
                                                selectedDoc.status === "processing" ? "bg-amber-400" : "bg-red-400"
                                            )} /> 
                                            {selectedDoc.status === "processed" ? "Ready" :
                                             selectedDoc.status === "processing" ? "Processing" : "Error"}
                                        </span>
                                    </div>
                                    <div className="p-3 bg-white/5 rounded-lg border border-white/5">
                                        <span className="text-xs text-slate-500 block mb-1">Type</span>
                                        <span className="text-white text-sm font-medium uppercase">
                                            {selectedDoc.name.split('.').pop() || "PDF"}
                                        </span>
                                    </div>
                                </div>
                            </div>

                            {/* AI Summary */}
                            <div className="bg-[#181b21] border border-white/5 rounded-2xl flex-1 flex flex-col overflow-hidden relative">
                                <div className="absolute top-0 left-0 w-1 h-full bg-gradient-to-b from-cyan-400 to-indigo-500" />

                                <div className="p-4 border-b border-white/5 bg-[#22262e] flex items-center justify-between">
                                    <h3 className="font-bold text-white text-sm flex items-center">
                                        <Zap className="w-4 h-4 text-cyan-400 mr-2" /> AI Summary
                                    </h3>
                                    <div className="flex items-center gap-2">
                                        {/* Read-only persona badge — persona is locked at upload time */}
                                        <span className="flex items-center gap-1.5 px-2.5 py-1 text-xs font-semibold rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 capitalize">
                                            <User className="w-3 h-3" />
                                            {persona.name}
                                        </span>
                                        <button
                                            onClick={handleExportSummary}
                                            className="p-1.5 bg-white/10 hover:bg-white/20 text-white rounded-lg transition-colors"
                                            title="Download Summary PDF"
                                        >
                                            <Download className="w-4 h-4" />
                                        </button>
                                    </div>
                                </div>

                                <div className="p-6 text-slate-300 space-y-4 text-sm leading-relaxed overflow-y-auto flex-1 flex flex-col justify-start">
                                    {loadingSummary ? (
                                        <div className="flex flex-col items-center justify-center py-12 text-slate-500 gap-2 flex-grow">
                                            <Loader2 className="w-8 h-8 animate-spin text-cyan-400" />
                                            <span>Generating {persona.name} summary...</span>
                                        </div>
                                    ) : summaryError ? (
                                        <div className="bg-red-500/10 p-4 rounded-lg border border-red-500/20 text-red-400">
                                            <strong className="block mb-1 text-xs uppercase tracking-wide">Error Loading Summary</strong>
                                            {summaryError}
                                        </div>
                                    ) : (
                                        <>
                                            <p className="bg-indigo-500/10 p-4 rounded-lg border border-indigo-500/20 text-indigo-200 whitespace-pre-wrap">
                                                <strong className="block text-indigo-400 mb-1 text-xs uppercase tracking-wide">Key Insight</strong>
                                                {summary}
                                            </p>

                                            <div>
                                                <h4 className="font-semibold text-white mb-2">Multi-Document Context</h4>
                                                <p className="text-slate-400 text-xs leading-normal">
                                                    You are viewing the {persona.name} analysis of the selected document. The chat is scoped to this file context. Switch documents in the dropdown above to audit other files in this workspace.
                                                </p>
                                            </div>
                                        </>
                                    )}
                                </div>
                            </div>
                        </>
                    )}

                    {!selectedDoc && (
                        <div className="bg-[#181b21] border border-white/5 rounded-2xl p-6 flex items-center justify-center min-h-[200px]">
                            <p className="text-slate-400 text-center">Select a document to view its summary</p>
                        </div>
                    )}
                </div>

                {/* RIGHT PANEL: Chat */}
                <div className="lg:col-span-7 h-full flex flex-col">
                    <div className="flex flex-col h-full cyber-card overflow-hidden shadow-2xl relative">
                        {/* Chat Header */}
                        <div className="p-4 border-b border-white/10 bg-[#0F172A]/80 backdrop-blur-md flex items-center justify-between z-10">
                            <div className="flex items-center space-x-3">
                                <div className="w-8 h-8 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center shadow-[0_0_10px_rgba(59,130,246,0.2)]">
                                    <Bot className="w-4 h-4 text-blue-400" />
                                </div>
                                <div>
                                    <h3 className="font-bold text-white text-sm">
                                        {selectedDoc ? `Analyzing: ${selectedDoc.name}` : 'Select a document'}
                                    </h3>
                                    <p className="text-[10px] text-emerald-400 font-medium">Online</p>
                                </div>
                            </div>
                            <div className="flex items-center gap-2">
                                {/* Persona badge — locked to upload-time selection */}
                                <span className="px-2.5 py-1 text-[10px] font-semibold rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 capitalize">
                                    {personaName}
                                </span>
                                <button onClick={handleExportPDF} className="group/btn p-1.5 hover:bg-white/10 rounded-lg transition-colors" title="Export PDF">
                                    <Download className="w-4 h-4 text-slate-500 group-hover/btn:text-blue-400" />
                                </button>
                                <button onClick={handleClearChat} className="group/btn p-1.5 hover:bg-white/10 rounded-lg transition-colors" title="Clear Chat">
                                    <RefreshCw className="w-4 h-4 text-slate-500 group-hover/btn:text-red-400" />
                                </button>
                            </div>
                        </div>

                        {/* Messages */}
                        <div
                            ref={scrollRef}
                            className="flex-1 overflow-y-auto custom-scrollbar p-6 space-y-6 scroll-smooth bg-[url('/noise.png')] bg-opacity-5"
                        >
                            <AnimatePresence initial={false}>
                                {messages.map((msg) => (
                                    <motion.div
                                        key={msg.id}
                                        initial={{ opacity: 0, y: 10 }}
                                        animate={{ opacity: 1, y: 0 }}
                                        className={cn("flex w-full", msg.role === "ai" ? "justify-start" : "justify-end")}
                                    >
                                        <div className={cn("max-w-[85%]", msg.role === "ai" ? "flex gap-3" : "")}>
                                            {msg.role === "ai" && (
                                                <div className="w-8 h-8 rounded-full bg-[#0F172A] border border-blue-500/20 flex items-center justify-center flex-shrink-0 mt-1 shadow-[0_0_10px_rgba(59,130,246,0.1)]">
                                                    <Sparkles className="w-4 h-4 text-blue-400" />
                                                </div>
                                            )}

                                            <div className={cn(
                                                "p-4 rounded-2xl text-sm leading-relaxed shadow-sm",
                                                msg.role === "ai"
                                                    ? "bg-[#0F172A]/80 border border-white/5 text-slate-200"
                                                    : "bg-gradient-to-br from-blue-600 to-cyan-500 text-white shadow-[0_0_15px_rgba(59,130,246,0.3)]"
                                            )}>
                                                {msg.documentName && (
                                                    <div className="text-xs text-blue-400 mb-1 font-medium">
                                                        📄 {msg.documentName}
                                                    </div>
                                                )}
                                                <p>{msg.content}</p>
                                            </div>
                                        </div>
                                    </motion.div>
                                ))}
                            </AnimatePresence>

                            {isTyping && (
                                <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex gap-3">
                                    <div className="w-8 h-8 rounded-full bg-[#22262e] border border-white/5 flex items-center justify-center flex-shrink-0">
                                        <Bot className="w-4 h-4 text-slate-500" />
                                    </div>
                                    <div className="bg-[#22262e] border border-white/5 p-3 rounded-2xl rounded-tl-none flex items-center gap-1">
                                        <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce" />
                                        <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce delay-100" />
                                        <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce delay-200" />
                                    </div>
                                </motion.div>
                            )}
                        </div>

                        {/* Input Area */}
                        <div className="p-5 bg-[#0F172A]/50 border-t border-white/10 backdrop-blur-md">
                            <form onSubmit={handleSend} className="relative group">
                                <div className="relative flex items-center bg-black/40 border border-white/10 rounded-xl overflow-hidden focus-within:ring-1 focus-within:ring-blue-500/50 focus-within:border-blue-500/50 transition-all">
                                    <input
                                        type="text"
                                        value={input}
                                        onChange={(e) => setInput(e.target.value)}
                                        placeholder={selectedDoc ? `Ask about ${selectedDoc.name}...` : "Select a document first..."}
                                        disabled={!selectedDoc}
                                        className="flex-1 bg-transparent text-white pl-4 pr-12 py-4 focus:outline-none placeholder:text-slate-600 disabled:opacity-50"
                                    />
                                    <div className="pr-2">
                                        <button
                                            type="submit"
                                            disabled={!input.trim() || !selectedDoc}
                                            className="p-2 bg-white/5 hover:bg-white text-slate-400 hover:text-black rounded-lg transition-all disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-slate-400"
                                        >
                                            <Send className="w-4 h-4" />
                                        </button>
                                    </div>
                                </div>
                            </form>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}

