import { useCallback, useState, useEffect } from 'react';
import { useDropzone } from 'react-dropzone';
import { useNavigate } from 'react-router-dom';
import { UploadCloud, File, X, AlertCircle, CheckCircle, Zap, Loader2, User } from 'lucide-react';
import { cn } from '../utils/cn';
import Button from './Button';
import GlassCard from './GlassCard';
import { motion, AnimatePresence } from 'framer-motion';
import { uploadDocuments, getPersonas } from '../api/documents.js';
import { useDocuments } from '../context/DocumentsContext.jsx';

export default function UploadDropzone({ onFilesSelected }) {
    const [files, setFiles] = useState([]);
    const [error, setError] = useState(null);
    const [uploading, setUploading] = useState(false);
    const [uploadDone, setUploadDone] = useState(false);

    // Persona state \u2014 populated from backend
    const [personas, setPersonas] = useState([{ id: 'executive', name: 'Executive' }]);
    const [selectedPersona, setSelectedPersona] = useState('executive');
    const [loadingPersonas, setLoadingPersonas] = useState(true);

    const navigate = useNavigate();
    const { refreshDocuments, startPolling } = useDocuments();

    // Fetch available personas from backend on mount
    useEffect(() => {
        let active = true;
        getPersonas()
            .then(data => {
                if (active && data?.personas?.length) {
                    setPersonas(data.personas);
                    setSelectedPersona(data.personas[0].id);
                }
            })
            .catch(() => { /* keep default */ })
            .finally(() => { if (active) setLoadingPersonas(false); });
        return () => { active = false; };
    }, []);

    const onDrop = useCallback((acceptedFiles, rejectedFiles) => {
        if (rejectedFiles.length > 0) {
            setError("Some files were rejected. Please upload only PDF, PNG, or JPG files.");
        } else {
            setError(null);
        }
        setUploadDone(false);
        setFiles(prev => [...prev, ...acceptedFiles]);
        if (onFilesSelected) {
            onFilesSelected(acceptedFiles);
        }
    }, [onFilesSelected]);

    const removeFile = (fileToRemove) => {
        setFiles(files.filter(file => file !== fileToRemove));
    };

    const { getRootProps, getInputProps, isDragActive } = useDropzone({
        onDrop,
        accept: {
            'application/pdf': ['.pdf'],
            'image/png': ['.png'],
            'image/jpeg': ['.jpg', '.jpeg']
        }
    });

    const handleStartAnalysis = async (e) => {
        e.stopPropagation();
        if (files.length === 0 || uploading) return;

        setUploading(true);
        setError(null);

        try {
            // Upload all files to the backend with the selected persona
            const result = await uploadDocuments(files, selectedPersona);

            // Refresh document list so Dashboard/Vault show the new docs
            await refreshDocuments();

            // Start polling so status updates while processing
            startPolling();

            setUploadDone(true);

            // Navigate to multi-doc analysis page with real doc IDs from backend
            const documentIds = (result.documents || []).map(d => d.id);
            const workspaceId = result.workspace_id;

            setTimeout(() => {
                navigate('/analyze', {
                    state: {
                        documentIds,
                        workspaceId,
                        uploadedDocuments: result.documents || [],
                        // Pass persona so downstream pages can use it
                        persona: selectedPersona,
                    }
                });
            }, 800);
        } catch (err) {
            setError(`Upload failed: ${err.message}`);
        } finally {
            setUploading(false);
        }
    };

    return (
        <div className="w-full max-w-2xl mx-auto space-y-8">

            {/* Drop Area */}
            <GlassCard className="p-0 overflow-hidden relative group">
                <div
                    {...getRootProps()}
                    className={cn(
                        "relative p-12 text-center cursor-pointer transition-all duration-300 border-2 border-dashed border-white/10 hover:border-primary/50",
                        isDragActive ? "bg-primary/5 border-primary" : "bg-transparent"
                    )}
                >
                    <input {...getInputProps()} />

                    <div className="absolute inset-0 bg-gradient-to-tr from-primary/5 to-secondary/5 opacity-0 group-hover:opacity-100 transition-opacity duration-500" />

                    <div className="relative z-10 flex flex-col items-center justify-center space-y-4">
                        <motion.div
                            animate={{ y: isDragActive ? -10 : 0 }}
                            className={cn(
                                "w-20 h-20 rounded-2xl flex items-center justify-center transition-all duration-300 shadow-2xl",
                                isDragActive ? "bg-primary text-white shadow-primary/30" : "bg-surface-glass border border-white/10 text-primary"
                            )}
                        >
                            <UploadCloud className={cn(
                                "w-10 h-10 transition-colors duration-300",
                                isDragActive ? "text-white" : "text-primary"
                            )} />
                        </motion.div>

                        <div className="space-y-2">
                            <p className="text-xl font-heading font-semibold text-white">
                                {isDragActive ? "Drop to upload" : "Click or drag files here"}
                            </p>
                            <p className="text-sm text-text-muted max-w-xs mx-auto">
                                Support for PDF, PNG, and JPG. Max file size 10MB.
                            </p>
                        </div>
                    </div>
                </div>
            </GlassCard>

            {/* Persona Selector */}
            <div className="bg-white/5 border border-white/10 rounded-2xl p-5 space-y-3">
                <div className="flex items-center gap-2 mb-1">
                    <User className="w-4 h-4 text-indigo-400" />
                    <span className="text-sm font-semibold text-white">Analysis Persona</span>
                    <span className="text-xs text-slate-500 ml-auto">Determines how the AI summarises your document</span>
                </div>
                {loadingPersonas ? (
                    <div className="flex items-center gap-2 text-xs text-slate-500">
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        Loading personas...
                    </div>
                ) : (
                    <div className="relative">
                        <select
                            id="persona-select"
                            value={selectedPersona}
                            onChange={e => setSelectedPersona(e.target.value)}
                            size={1}
                            style={{
                                scrollbarWidth: 'thin',
                                scrollbarColor: 'rgba(99,102,241,0.5) rgba(255,255,255,0.05)'
                            }}
                            className="
                                w-full px-4 py-2.5 pr-10
                                rounded-xl text-sm font-semibold
                                bg-white/5 border border-white/10 text-white
                                appearance-none cursor-pointer
                                transition-all duration-200
                                hover:border-indigo-500/50 focus:outline-none focus:border-indigo-500/70 focus:ring-1 focus:ring-indigo-500/40
                                [&>option]:bg-[#1a1f35] [&>option]:text-white [&>option]:py-1
                            "
                        >
                            {personas.map(p => (
                                <option key={p.id} value={p.id}>
                                    {p.name}
                                </option>
                            ))}
                        </select>
                        {/* Custom chevron icon */}
                        <div className="pointer-events-none absolute inset-y-0 right-3 flex items-center">
                            <svg className="w-4 h-4 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                                <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                            </svg>
                        </div>
                    </div>
                )}
            </div>


            {/* Error Message */}
            <AnimatePresence>
                {error && (
                    <motion.div
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: 'auto' }}
                        exit={{ opacity: 0, height: 0 }}
                        className="flex items-center p-4 text-sm text-error bg-error/10 border border-error/20 rounded-xl"
                    >
                        <AlertCircle className="w-4 h-4 mr-2 flex-shrink-0" />
                        {error}
                    </motion.div>
                )}
            </AnimatePresence>

            {/* Selected Files List */}
            <AnimatePresence>
                {files.length > 0 && (
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="space-y-4"
                    >
                        <div className="flex items-center justify-between px-2">
                            <h3 className="text-sm font-semibold text-text-muted uppercase tracking-wider">Ready to Process ({files.length})</h3>
                            <Button variant="ghost" size="sm" onClick={(e) => { e.stopPropagation(); setFiles([]); setUploadDone(false); }} className="text-error hover:text-white hover:bg-error/20">Clear All</Button>
                        </div>

                        <div className="space-y-3">
                            {files.map((file, index) => (
                                <motion.div
                                    initial={{ opacity: 0, x: -20 }}
                                    animate={{ opacity: 1, x: 0 }}
                                    transition={{ delay: index * 0.1 }}
                                    key={`${file.name}-${index}`}
                                    className="flex items-center justify-between p-4 bg-white/5 border border-white/5 rounded-xl group hover:border-primary/20 transition-all"
                                >
                                    <div className="flex items-center space-x-4 overflow-hidden">
                                        <div className="p-2.5 bg-gradient-to-br from-primary/20 to-secondary/20 rounded-lg text-primary">
                                            <File className="w-5 h-5" />
                                        </div>
                                        <div className="min-w-0">
                                            <p className="text-sm font-medium text-white truncate group-hover:text-primary transition-colors">{file.name}</p>
                                            <p className="text-xs text-text-muted">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                                        </div>
                                    </div>
                                    <div className="flex items-center space-x-2">
                                        {uploadDone
                                            ? <CheckCircle className="w-4 h-4 text-emerald-400" />
                                            : <span className="w-2 h-2 rounded-full bg-success" />
                                        }
                                        <button
                                            onClick={(e) => { e.stopPropagation(); removeFile(file); }}
                                            disabled={uploading}
                                            className="p-1.5 text-text-muted hover:text-error hover:bg-error/10 rounded-lg transition-colors disabled:opacity-40"
                                        >
                                            <X className="w-4 h-4" />
                                        </button>
                                    </div>
                                </motion.div>
                            ))}
                        </div>

                        <div className="pt-4 flex justify-end">
                            <Button
                                size="lg"
                                className="w-full sm:w-auto shadow-xl shadow-primary/20"
                                icon={uploading ? Loader2 : uploadDone ? CheckCircle : Zap}
                                onClick={handleStartAnalysis}
                                disabled={uploading || uploadDone}
                            >
                                {uploading ? "Uploading..." : uploadDone ? "Uploaded!" : `Start Analysis \u2014 ${personas.find(p => p.id === selectedPersona)?.name || selectedPersona}`}
                            </Button>
                        </div>
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    );
}
