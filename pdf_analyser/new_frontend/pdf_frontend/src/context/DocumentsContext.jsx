// src/context/DocumentsContext.jsx
// Global document state — shared by Dashboard, Vault, DocumentDetail, etc.
// Replaces mock.js DOCUMENTS everywhere.

import { createContext, useContext, useState, useCallback, useRef } from "react";
import { listDocuments, deleteDocument as apiDeleteDocument } from "../api/documents.js";

const DocumentsContext = createContext(null);

/**
 * Provider — wrap your router with this so every page shares document state.
 */
export function DocumentsProvider({ children }) {
    const [documents, setDocuments] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const pollingRef = useRef(null);

    // ---------------------------------------------------------------------------
    // Fetch / refresh
    // ---------------------------------------------------------------------------
    const refreshDocuments = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const data = await listDocuments();
            // Normalise: backend returns { count, documents }
            const docs = (data.documents || []).map((d) => ({
                id: d.id,
                filename: d.filename,
                name: d.filename,            // alias used in some UI components
                status: d.status === "completed" ? "processed" : (d.status === "failed" ? "error" : d.status),
                upload_time: d.upload_time,
                date: d.upload_time
                    ? new Date(d.upload_time).toLocaleDateString()
                    : "Unknown",
                size: d.size_kb ? `${d.size_kb} KB` : "—",
                summary: null,               // loaded lazily on detail page
            }));
            setDocuments(docs);
            return docs;
        } catch (err) {
            setError(err.message);
            return [];
        } finally {
            setLoading(false);
        }
    }, []);

    // ---------------------------------------------------------------------------
    // Polling — auto-refreshes while any document is still processing
    // ---------------------------------------------------------------------------
    const startPolling = useCallback(() => {
        if (pollingRef.current) return; // already polling
        pollingRef.current = setInterval(async () => {
            const docs = await refreshDocuments();
            const stillProcessing = docs.some(
                (d) => d.status === "processing" || d.status === "uploaded"
            );
            if (!stillProcessing) {
                clearInterval(pollingRef.current);
                pollingRef.current = null;
            }
        }, 3000);
    }, [refreshDocuments]);

    const stopPolling = useCallback(() => {
        if (pollingRef.current) {
            clearInterval(pollingRef.current);
            pollingRef.current = null;
        }
    }, []);

    // ---------------------------------------------------------------------------
    // Delete
    // ---------------------------------------------------------------------------
    const deleteDocument = useCallback(async (docId) => {
        try {
            await apiDeleteDocument(docId);
            setDocuments((prev) => prev.filter((d) => d.id !== docId));
        } catch (err) {
            throw err;
        }
    }, []);

    // ---------------------------------------------------------------------------
    // Get single document from cache
    // ---------------------------------------------------------------------------
    const getDocument = useCallback(
        (id) => documents.find((d) => d.id === Number(id)),
        [documents]
    );

    return (
        <DocumentsContext.Provider
            value={{
                documents,
                loading,
                error,
                refreshDocuments,
                deleteDocument,
                getDocument,
                startPolling,
                stopPolling,
            }}
        >
            {children}
        </DocumentsContext.Provider>
    );
}

/**
 * Hook — use this in any component instead of importing mock.js
 */
export function useDocuments() {
    const ctx = useContext(DocumentsContext);
    if (!ctx) throw new Error("useDocuments must be used inside <DocumentsProvider>");
    return ctx;
}
