import { useState, useEffect } from "react";
import { useParams, useLocation, Link, Navigate } from "react-router-dom";
import { FileText, ArrowLeft, ShieldCheck, Zap, Maximize2, Download, Loader2 } from "lucide-react";
import Button from "../components/Button";
import ChatInterface from "../components/ChatInterface";
import { useDocuments } from "../context/DocumentsContext";
import { getDocumentSummary } from "../api/documents";
import { jsPDF } from "jspdf";

export default function DocumentDetail() {
    const { id } = useParams();
    const location = useLocation();
    const { getDocument } = useDocuments();
    const doc = getDocument(id);

    // Persona is locked to what was selected at upload time.
    // It can be passed via navigation state; defaults to "executive".
    const personaId = (location.state?.persona || "executive").toLowerCase();
    const personaName = personaId.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());

    const [summary, setSummary] = useState("Loading summary...");
    const [loadingSummary, setLoadingSummary] = useState(false);
    const [summaryError, setSummaryError] = useState(null);

    useEffect(() => {
        if (!doc) return;
        let isCurrent = true;
        const fetchSummary = async () => {
            setLoadingSummary(true);
            setSummaryError(null);
            try {
                const res = await getDocumentSummary(doc.id, personaId);
                if (isCurrent) {
                    setSummary(res.summary || "No summary available.");
                }
            } catch (err) {
                if (isCurrent) {
                    setSummaryError(err.message);
                }
            } finally {
                if (isCurrent) {
                    setLoadingSummary(false);
                }
            }
        };

        fetchSummary();

        return () => {
            isCurrent = false;
        };
    }, [doc?.id, personaId]);

    const handleExportSummary = () => {
        const docPDF = new jsPDF();
        docPDF.setFontSize(16);
        docPDF.text(`${personaName} Summary: ${doc?.name}`, 10, 10);
        docPDF.setFontSize(12);
        docPDF.text(`Persona: ${personaName}`, 10, 20);
        docPDF.text(summary || "No summary available.", 10, 30, { maxWidth: 180 });
        docPDF.save(`${doc?.name}_summary.pdf`);
    };

    if (!doc) return <Navigate to="/dashboard" />;

    return (
        <div className="h-[calc(100vh-6rem)] md:h-[calc(100vh-5rem)] flex flex-col w-full max-w-[1600px] mx-auto animate-fade-in">

            {/* Top Navigation Bar */}
            <div className="flex items-center justify-between pb-4 px-2">
                <Link to="/dashboard" className="flex items-center text-sm text-slate-400 hover:text-white transition-colors group">
                    <ArrowLeft className="w-4 h-4 mr-2 group-hover:-translate-x-1 transition-transform" />
                    Back to Dashboard
                </Link>
                <div className="flex items-center gap-3">
                    <span className="flex items-center px-3 py-1 bg-[#181b21] rounded-full text-xs text-emerald-400 border border-white/5">
                        <ShieldCheck className="w-3 h-3 mr-1.5" /> Secure Session
                    </span>
                    <Link to={`/documents/${id}/ask`}>
                        <Button variant="ghost" size="sm" className="text-slate-400 hover:text-blue-400 hover:bg-blue-500/10">
                            <Maximize2 className="w-4 h-4 mr-2" /> Start Analysis
                        </Button>
                    </Link>
                </div>
            </div>

            <div className="flex-1 grid lg:grid-cols-12 gap-6 min-h-0">

                {/* LEFT PANEL: Document Summary */}
                <div className="lg:col-span-5 flex flex-col gap-6 overflow-y-auto pr-2 custom-scrollbar">

                    {/* Header Info */}
                    <div className="bg-[#181b21] border border-white/5 rounded-2xl p-6">
                        <div className="flex items-center gap-4 mb-6">
                            <div className="w-12 h-12 rounded-xl bg-[#22262e] flex items-center justify-center text-white border border-white/5">
                                <FileText className="w-6 h-6" />
                            </div>
                            <div>
                                <h1 className="text-xl font-bold text-white leading-tight">{doc.name}</h1>
                                <p className="text-xs text-slate-500 mt-1">{doc.date} • {doc.size}</p>
                            </div>
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                            <div className="p-3 bg-white/5 rounded-lg border border-white/5">
                                <span className="text-xs text-slate-500 block mb-1">Status</span>
                                <span className="text-emerald-400 text-sm font-medium flex items-center">
                                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mr-2" /> Ready
                                </span>
                            </div>
                            <div className="p-3 bg-white/5 rounded-lg border border-white/5">
                                <span className="text-xs text-slate-500 block mb-1">Tokens</span>
                                <span className="text-white text-sm font-medium">4,521</span>
                            </div>
                        </div>
                    </div>

                    {/* AI Summary */}
                    <div className="bg-[#181b21] border border-white/5 rounded-2xl flex-1 flex flex-col overflow-hidden relative">
                        <div className="absolute top-0 left-0 w-1 h-full bg-gradient-to-b from-cyan-400 to-indigo-500" />

                        <div className="p-4 border-b border-white/5 bg-[#22262e] flex items-center justify-between">
                            <h3 className="font-bold text-white text-sm flex items-center">
                                <Zap className="w-4 h-4 text-cyan-400 mr-2" /> AI {personaName} Summary
                            </h3>
                            <div className="flex items-center gap-2">
                                {/* Persona badge — read-only, set at upload time */}
                                <span className="px-2.5 py-1 text-xs font-semibold rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 capitalize">
                                    {personaName}
                                </span>
                                <button
                                    onClick={handleExportSummary}
                                    className="p-1.5 bg-white/10 hover:bg-white/20 text-white rounded-lg transition-colors"
                                    title="Export Summary PDF"
                                >
                                    <Download className="w-4 h-4" />
                                </button>
                            </div>
                        </div>

                        <div className="p-6 text-slate-300 space-y-4 text-sm leading-relaxed overflow-y-auto flex-1 flex flex-col justify-start">
                            {loadingSummary ? (
                                <div className="flex flex-col items-center justify-center py-12 text-slate-500 gap-2 flex-grow">
                                    <Loader2 className="w-8 h-8 animate-spin text-cyan-400" />
                                    <span>Loading {personaName} summary...</span>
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
                                        <h4 className="font-semibold text-white mb-2">Detailed Analysis</h4>
                                        <p className="text-slate-400 text-xs leading-normal">
                                            This summary was generated using the <span className="text-indigo-300 font-medium">{personaName}</span> persona chosen at upload. You can chat in the right panel to dive deeper into the content.
                                        </p>
                                    </div>
                                </>
                            )}
                        </div>
                    </div>
                </div>

                {/* RIGHT PANEL: Chat */}
                <div className="lg:col-span-7 h-full flex flex-col">
                    <ChatInterface docId={doc.id} docName={doc.name} selectedPersona={{ id: personaId, name: personaName }} />
                </div>

            </div>
        </div>
    );
}
