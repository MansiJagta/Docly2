// src/api/profile.js
// Profile and settings API calls.

import { apiRequest } from "./client.js";

/**
 * GET /profile/me
 * Returns { id, profile_uuid, display_name, device_name, app_version, created_at }
 */
export async function getProfile() {
    return apiRequest("/profile/me");
}

/**
 * GET /profile/settings
 * Returns { id, profile_id, theme, default_persona, ai_model, custom_settings, updated_at }
 */
export async function getSettings() {
    return apiRequest("/profile/settings");
}

/**
 * PUT /profile/settings
 * Updates one or more settings fields.
 *
 * @param {{ theme?, default_persona?, ai_model?, custom_settings? }} payload
 */
export async function updateSettings(payload) {
    return apiRequest("/profile/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
}
