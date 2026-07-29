// src/api/client.js
// Central API client — all requests go through http://127.0.0.1:8000

export const BASE_URL = "http://127.0.0.1:8000";

/**
 * JSON request helper.
 * Throws an Error with the server message on non-2xx responses.
 */
export async function apiRequest(path, options = {}) {
    const url = `${BASE_URL}${path}`;
    const response = await fetch(url, {
        ...options,
        headers: {
            ...(options.headers || {}),
        },
    });

    if (!response.ok) {
        let message = `HTTP ${response.status}`;
        try {
            const data = await response.json();
            message = data.detail || data.message || message;
        } catch (_) { /* ignore */ }
        throw new Error(message);
    }

    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
        return response.json();
    }
    return response;
}

/**
 * Streams a text/event-stream response token by token.
 * Calls onToken(token) for each chunk, then returns the full answer.
 *
 * @param {string} path
 * @param {object} body        - JSON body for the POST request
 * @param {function} onToken   - called with each streamed string chunk
 * @returns {Promise<string>}  - resolves to the full concatenated answer
 */
export async function streamRequest(path, body, onToken) {
    const url = `${BASE_URL}${path}`;
    const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });

    if (!response.ok) {
        let message = `HTTP ${response.status}`;
        try {
            const data = await response.json();
            message = data.detail || data.message || message;
        } catch (_) { /* ignore */ }
        throw new Error(message);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let fullAnswer = "";

    while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        fullAnswer += chunk;
        onToken(chunk);
    }

    return fullAnswer;
}
