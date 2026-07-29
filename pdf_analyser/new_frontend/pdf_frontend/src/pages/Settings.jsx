import { useState, useEffect } from "react";
import { User, Bell, Shield, Save, LogOut, Loader2, Sparkles } from "lucide-react";
import Button from "../components/Button";
import { motion } from "framer-motion";
import { getProfile, getSettings, updateSettings } from "../api/profile";

export default function Settings() {
    const [activeTab, setActiveTab] = useState("profile");
    const [profile, setProfile] = useState(null);
    const [settings, setSettings] = useState(null);
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState(null);
    const [successMsg, setSuccessMsg] = useState("");

    const tabs = [
        { id: "profile", label: "Profile Info", icon: User },
        { id: "app-settings", label: "AI Preferences", icon: Sparkles },
    ];

    useEffect(() => {
        let isCurrent = true;
        const loadProfileAndSettings = async () => {
            try {
                const [profRes, setRes] = await Promise.all([
                    getProfile(),
                    getSettings()
                ]);
                const pData = profRes;
                const sData = setRes;

                if (isCurrent) {
                    setProfile(pData);
                    setSettings(sData);
                }
            } catch (err) {
                if (isCurrent) {
                    setError(err.message);
                }
            } finally {
                if (isCurrent) {
                    setLoading(false);
                }
            }
        };

        loadProfileAndSettings();
        return () => { isCurrent = false; };
    }, []);

    const handleSaveSettings = async (updatedFields) => {
        setSaving(true);
        setError(null);
        setSuccessMsg("");
        try {
            const res = await updateSettings(updatedFields);
            setSettings(res.settings);
            setSuccessMsg("Settings updated successfully!");
            setTimeout(() => setSuccessMsg(""), 3000);
        } catch (err) {
            setError(err.message);
        } finally {
            setSaving(false);
        }
    };

    if (loading) {
        return (
            <div className="min-h-[60vh] flex flex-col items-center justify-center text-slate-500 gap-3">
                <Loader2 className="w-8 h-8 animate-spin text-blue-400" />
                <span>Loading Local Profile Preferences...</span>
            </div>
        );
    }

    return (
        <div className="min-h-screen bg-[linear-gradient(135deg,#0a2463_0%,#020b1f_100%)] text-white p-6 md:p-12 animate-fade-in">
            <div className="max-w-4xl mx-auto space-y-8">
                {/* Header */}
                <div>
                    <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-cyan-400">
                        Settings
                    </h1>
                    <p className="text-slate-400 mt-2">Manage your secure local environment and AI presets.</p>
                </div>

                {/* Main Layout */}
                <div className="flex flex-col md:flex-row gap-8">
                    {/* Sidebar Tabs */}
                    <div className="w-full md:w-64 flex-shrink-0 space-y-2">
                        {tabs.map((tab) => (
                            <button
                                key={tab.id}
                                onClick={() => setActiveTab(tab.id)}
                                className={`w-full flex items-center p-3 rounded-xl transition-all duration-300 font-medium ${activeTab === tab.id
                                        ? "bg-gradient-to-r from-blue-700 to-cyan-600 text-white shadow-lg shadow-blue-900/50"
                                        : "hover:bg-white/5 text-slate-400 hover:text-white"
                                    }`}
                            >
                                <tab.icon className="w-5 h-5 mr-3" />
                                {tab.label}
                            </button>
                        ))}
                    </div>

                    {/* Content Area */}
                    <div className="flex-1 bg-white/5 backdrop-filter backdrop-blur-xl border border-white/10 rounded-2xl p-6 md:p-8 shadow-2xl">
                        {error && (
                            <div className="bg-red-500/10 border border-red-500/20 text-red-400 p-4 rounded-xl mb-6 text-sm">
                                {error}
                            </div>
                        )}
                        {successMsg && (
                            <div className="bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 p-4 rounded-xl mb-6 text-sm">
                                {successMsg}
                            </div>
                        )}

                        <motion.div
                            key={activeTab}
                            initial={{ opacity: 0, y: 10 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ duration: 0.3 }}
                        >
                            {activeTab === "profile" && (
                                <ProfileTab profile={profile} />
                            )}
                            {activeTab === "app-settings" && (
                                <AppSettingsTab
                                    settings={settings}
                                    onSave={handleSaveSettings}
                                    saving={saving}
                                />
                            )}
                        </motion.div>
                    </div>
                </div>
            </div>
        </div>
    );
}

function ProfileTab({ profile }) {
    if (!profile) return null;

    const initials = (profile.display_name || "Agent")
        .split(" ")
        .map(n => n[0])
        .join("")
        .toUpperCase();

    return (
        <div className="space-y-6">
            <h2 className="text-xl font-bold border-b border-white/10 pb-4">Local Profile Meta</h2>
            <div className="flex items-center gap-6">
                <div className="w-20 h-20 rounded-xl bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center text-2xl font-bold shadow-lg">
                    {initials}
                </div>
                <div>
                    <h3 className="text-white font-semibold text-lg">{profile.display_name}</h3>
                    <p className="text-xs text-slate-400 mt-1">Device: {profile.device_name}</p>
                </div>
            </div>

            <div className="grid gap-6 md:grid-cols-2">
                <div className="space-y-2 bg-black/20 p-4 rounded-xl border border-white/5">
                    <span className="text-xs text-slate-500 block mb-1">Local Profile UUID</span>
                    <span className="text-white text-xs font-mono break-all">{profile.profile_uuid}</span>
                </div>
                <div className="space-y-2 bg-black/20 p-4 rounded-xl border border-white/5">
                    <span className="text-xs text-slate-500 block mb-1">App Schema Version</span>
                    <span className="text-white text-xs font-mono">{profile.app_version || "1.0.0"}</span>
                </div>
                <div className="space-y-2 bg-black/20 p-4 rounded-xl border border-white/5">
                    <span className="text-xs text-slate-500 block mb-1">Created At</span>
                    <span className="text-white text-xs font-mono">{profile.created_at}</span>
                </div>
            </div>
        </div>
    );
}

function AppSettingsTab({ settings, onSave, saving }) {
    const [persona, setPersona] = useState(settings?.default_persona || "executive");
    const [theme, setTheme] = useState(settings?.theme || "dark");
    const [model, setModel] = useState(settings?.ai_model || "qwen2.5:1.5b");

    const handleSave = () => {
        onSave({
            default_persona: persona,
            theme: theme,
            ai_model: model,
        });
    };

    return (
        <div className="space-y-6">
            <h2 className="text-xl font-bold border-b border-white/10 pb-4">AI Preferences</h2>

            <div className="space-y-4">
                <div className="space-y-2">
                    <label className="text-sm text-slate-400">Default Analysis Persona</label>
                    <select
                        value={persona}
                        onChange={(e) => setPersona(e.target.value)}
                        className="w-full bg-black/40 border border-white/10 rounded-lg p-3 text-white focus:outline-none focus:border-blue-500"
                    >
                        <option value="executive">👔 Executive (Business insights & decisions)</option>
                        <option value="technical">🛠️ Technical (Architecture & system details)</option>
                        <option value="academic">🎓 Academic (Structured & formal citations)</option>
                        <option value="creative">🎨 Creative (Brainstorming & ideas)</option>
                    </select>
                </div>

                <div className="space-y-2">
                    <label className="text-sm text-slate-400">Preferred Local Model</label>
                    <select
                        value={model}
                        onChange={(e) => setModel(e.target.value)}
                        className="w-full bg-black/40 border border-white/10 rounded-lg p-3 text-white focus:outline-none focus:border-blue-500"
                    >
                        <option value="qwen2.5:1.5b">qwen2.5:1.5b (Fast & light local model)</option>
                        <option value="llama3:8b">llama3:8b (Higher accuracy, requires more RAM)</option>
                        <option value="mistral">mistral (General balance)</option>
                    </select>
                </div>

                <div className="space-y-2">
                    <label className="text-sm text-slate-400">Visual Theme</label>
                    <select
                        value={theme}
                        onChange={(e) => setTheme(e.target.value)}
                        className="w-full bg-black/40 border border-white/10 rounded-lg p-3 text-white focus:outline-none focus:border-blue-500"
                    >
                        <option value="dark">Dark Theme (Cyberpunk Navy)</option>
                        <option value="light">Light Theme (Minimalist Slate)</option>
                    </select>
                </div>
            </div>

            <div className="pt-4 flex justify-end">
                <Button onClick={handleSave} disabled={saving} className="bg-blue-600 hover:bg-blue-500 min-w-[120px]">
                    {saving ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Save className="w-4 h-4 mr-2" />}
                    Save Changes
                </Button>
            </div>
        </div>
    );
}
