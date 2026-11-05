const { createApp, ref, reactive, onMounted, computed, watch } = Vue;

createApp({
    setup() {
        // THEME (light/dark)
        const theme = ref('light');
        const applyTheme = () => {
            document.documentElement.setAttribute('data-theme', theme.value);
        };
        const toggleTheme = () => {
            theme.value = theme.value === 'dark' ? 'light' : 'dark';
            localStorage.setItem('app_theme', theme.value);
            applyTheme();
        };
        // Initialize theme from storage or system preference
        const stored = typeof window !== 'undefined' ? localStorage.getItem('app_theme') : null;
        if (stored) {
            theme.value = stored;
        } else if (typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
            theme.value = 'dark';
        }
        applyTheme();

        // Authentication state
        const isAuthenticated = ref(false);
        const isLogin = ref(true);
        const showForgot = ref(false);
        const loading = ref(false);
        const error = ref('');
        const success = ref('');
        
        // Form data
        const form = reactive({
            username: '',
            email: '',
            password: '',
            role: 'stagiaire'
        });
        
        const forgotEmail = ref('');
        const forgotSuccess = ref('');
        const forgotError = ref('');
        
        // Validation
        const validationErrors = reactive({
            username: '',
            email: '',
            password: ''
        });
        
        // User data
        const user = reactive({
            id: null,
            username: '',
            email: '',
            role: ''
        });
        
        // Dashboard data for different roles
        const dashboardData = reactive({
            attestationsStage: [],
            students: [],
            encadrants: [],
            affectations: [],
            projets: [],
            mesStagiaires: [],
            monProjet: null
        });
        
        // Form states for different operations
        const forms = reactive({
            attestation: {
                organisation: 'Ooredoo Tunisie',
                sujet: '',
                date_debut: '',
                date_fin: '',
                encadrant_nom: '',
                encadrant_fonction: ''
            },
            affectation: {
                stagiaire_id: '',
                encadrant_id: ''
            },
            projet: {
                id: null,
                type: '',
                titre: '',
                objet: '',
                outils: ''
            }
        });
        
        // UI state
        const ui = reactive({
            showAttestationModal: false,
            showProjetModal: false,
            showUserEditModal: false,
            showChatbotStats: false,
            projetModalMode: 'create',
            attestationRHActionId: null,
            confirmDeleteId: null
        });
        
        // Chatbot state
        const chat = reactive({
            messages: [],
            newMessage: '',
            lastSuggestions: [],
            initialSuggestions: [],
            feedbackState: {},
            stats: null,
            statsLoading: false
        });

        // Validation functions
        const validateUsername = (username) => {
            if (!username) return "Le nom d'utilisateur est requis";
            if (username.length < 3) return "Le nom d'utilisateur doit contenir au moins 3 caractères";
            if (username.length > 20) return "Le nom d'utilisateur doit contenir moins de 20 caractères";
            if (!/^[a-zA-Z0-9_]+$/.test(username)) return "Le nom d'utilisateur ne peut contenir que des lettres, chiffres et tirets bas";
            return '';
        };

        const validateEmail = (email) => {
            if (!email) return "L'email est requis";
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailRegex.test(email)) return 'Veuillez saisir une adresse email valide';
            return '';
        };

        const validatePassword = (password) => {
            if (!password) return 'Le mot de passe est requis';
            if (password.length < 6) return 'Le mot de passe doit contenir au moins 6 caractères';
            if (password.length > 50) return 'Le mot de passe est trop long';
            return '';
        };

        const validateField = (field, value) => {
            switch (field) {
                case 'username':
                    validationErrors.username = validateUsername(value);
                    break;
                case 'email':
                    validationErrors.email = validateEmail(value);
                    break;
                case 'password':
                    validationErrors.password = validatePassword(value);
                    break;
            }
        };

        const validateForm = () => {
            validationErrors.username = validateUsername(form.username);
            if (!isLogin.value) {
                validationErrors.email = validateEmail(form.email);
            }
            validationErrors.password = validatePassword(form.password);
            
            return !validationErrors.username && 
                   (isLogin.value || !validationErrors.email) && 
                   !validationErrors.password;
        };

        // Authentication methods
        const checkAuth = async () => {
            try {
                const response = await axios.get('/api/user');
                if (response.data.authenticated) {
                    isAuthenticated.value = true;
                    Object.assign(user, response.data.user);
                } else {
                    isAuthenticated.value = false;
                }
            } catch (err) {
                isAuthenticated.value = false;
            }
        };

        const login = async () => {
            if (!validateForm()) return;
            
            try {
                loading.value = true;
                error.value = '';
                success.value = '';
                const response = await axios.post('/api/login', {
                    username: form.username,
                    password: form.password
                });
                isAuthenticated.value = true;
                Object.assign(user, response.data.user);
            } catch (err) {
                error.value = err.response?.data?.error || "Échec de la connexion";
            } finally {
                loading.value = false;
            }
        };

        const register = async () => {
            if (!validateForm()) return;
            
            try {
                loading.value = true;
                error.value = '';
                success.value = '';
                await axios.post('/api/register', form);
                success.value = 'Inscription réussie ! Veuillez vous connecter.';
                isLogin.value = true;
                // Reset form
                Object.keys(form).forEach(key => {
                    if (key !== 'role') form[key] = '';
                    else form[key] = 'stagiaire';
                });
                Object.keys(validationErrors).forEach(key => validationErrors[key] = '');
            } catch (err) {
                error.value = err.response?.data?.error || "Échec de l'inscription";
            } finally {
                loading.value = false;
            }
        };

        const logout = async () => {
            try {
                await axios.post('/api/logout');
                isAuthenticated.value = false;
                Object.keys(user).forEach(key => user[key] = key === 'role' ? '' : null);
                chat.messages = [];
            } catch (err) {
                console.error('Logout failed:', err);
            }
        };

        // New functions for button actions
        const createAffectation = async () => {
            if (!forms.affectation.stagiaire_id || !forms.affectation.encadrant_id) {
                error.value = 'Veuillez sélectionner un stagiaire et un encadrant';
                return;
            }
            
            try {
                loading.value = true;
                await axios.post('/api/affectations', forms.affectation);
                success.value = 'Affectation créée avec succès';
                forms.affectation.stagiaire_id = '';
                forms.affectation.encadrant_id = '';
                await fetchAffectations();
            } catch (err) {
                error.value = err.response?.data?.error || "Échec de la création de l'affectation";
            } finally {
                loading.value = false;
            }
        };

        const deleteAffectation = async (id) => {
            if (!confirm('Êtes-vous sûr de vouloir supprimer cette affectation ?')) return;
            
            try {
                await axios.delete(`/api/affectations/${id}`);
                success.value = 'Affectation supprimée avec succès';
                await fetchAffectations();
            } catch (err) {
                error.value = err.response?.data?.error || "Échec de la suppression de l'affectation";
            }
        };

        const createProjet = async () => {
            if (!forms.projet.titre || !forms.projet.type || !forms.projet.objet) {
                error.value = 'Veuillez remplir tous les champs obligatoires';
                return;
            }
            
            try {
                loading.value = true;
                if (ui.projetModalMode === 'create') {
                    await axios.post('/api/projets', forms.projet);
                    success.value = 'Projet créé avec succès';
                } else {
                    await axios.put(`/api/projets/${forms.projet.id}`, forms.projet);
                    success.value = 'Projet mis à jour avec succès';
                }
                ui.showProjetModal = false;
                resetProjetForm();
                await fetchProjets();
            } catch (err) {
                error.value = err.response?.data?.error || 'Échec de la sauvegarde du projet';
            } finally {
                loading.value = false;
            }
        };

        const editProjet = (projet) => {
            forms.projet = { ...projet };
            ui.projetModalMode = 'edit';
            ui.showProjetModal = true;
        };

        const deleteProjet = async (id) => {
            if (!confirm('Êtes-vous sûr de vouloir supprimer ce projet ?')) return;
            
            try {
                await axios.delete(`/api/projets/${id}`);
                success.value = 'Projet supprimé avec succès';
                await fetchProjets();
            } catch (err) {
                error.value = err.response?.data?.error || 'Échec de la suppression du projet';
            }
        };

        const resetProjetForm = () => {
            forms.projet = {
                id: null,
                type: '',
                titre: '',
                objet: '',
                outils: ''
            };
        };

        const submitAttestationRequest = async () => {
            if (!forms.attestation.organisation || !forms.attestation.sujet || 
                !forms.attestation.date_debut || !forms.attestation.date_fin) {
                error.value = 'Veuillez remplir tous les champs obligatoires';
                return;
            }
            
            try {
                loading.value = true;
                await axios.post('/api/attestations-stage', forms.attestation);
                success.value = "Demande d'attestation envoyée avec succès";
                resetAttestationForm();
                await fetchAttestationsStage();
            } catch (err) {
                error.value = err.response?.data?.error || "Échec de l'envoi de la demande";
            } finally {
                loading.value = false;
            }
        };

        const resetAttestationForm = () => {
            forms.attestation = {
                organisation: 'Ooredoo Tunisie',
                sujet: '',
                date_debut: '',
                date_fin: '',
                encadrant_nom: '',
                encadrant_fonction: ''
            };
        };

        const deleteAttestation = async (id) => {
            if (!confirm('Êtes-vous sûr de vouloir supprimer cette demande ?')) return;
            
            try {
                await axios.delete(`/api/attestations-stage/${id}`);
                success.value = 'Demande supprimée avec succès';
                await fetchAttestationsStage();
            } catch (err) {
                error.value = err.response?.data?.error || 'Échec de la suppression';
            }
        };

        const forgotPassword = async () => {
            forgotSuccess.value = '';
            forgotError.value = '';
            if (!forgotEmail.value) {
                forgotError.value = 'Veuillez saisir votre adresse email.';
                return;
            }
            try {
                loading.value = true;
                await axios.post('/api/forgot-password', { email: forgotEmail.value });
                forgotSuccess.value = 'Un lien de réinitialisation a été envoyé à votre email.';
            } catch (err) {
                forgotError.value = err.response?.data?.error || "Échec de l'envoi de l'email de réinitialisation.";
            } finally {
                loading.value = false;
            }
        };

        // Data fetching methods
        const fetchDashboardData = async () => {
            if (!isAuthenticated.value) return;
            
            try {
                switch (user.role) {
                    case 'RH':
                        await Promise.all([
                            fetchAttestationsStage(),
                            fetchUsers(),
                            fetchAffectations()
                        ]);
                        break;
                    case 'encadrant':
                        await Promise.all([
                            fetchProjets(),
                            fetchMesStagiaires()
                        ]);
                        break;
                    case 'stagiaire':
                        await Promise.all([
                            fetchAttestationsStage(),
                            fetchMonProjet()
                        ]);
                        break;
                }
            } catch (err) {
                console.error('Failed to fetch dashboard data:', err);
            }
        };

        const fetchAttestationsStage = async () => {
            try {
                const response = await axios.get('/api/attestations-stage');
                dashboardData.attestationsStage = response.data;
            } catch (err) {
                dashboardData.attestationsStage = [];
            }
        };

        const fetchUsers = async () => {
            try {
                const response = await axios.get('/api/users');
                dashboardData.students = response.data.students;
                dashboardData.encadrants = response.data.encadrants;
            } catch (err) {
                dashboardData.students = [];
                dashboardData.encadrants = [];
            }
        };

        const fetchAffectations = async () => {
            try {
                const response = await axios.get('/api/affectations');
                dashboardData.affectations = response.data;
            } catch (err) {
                dashboardData.affectations = [];
            }
        };

        const fetchProjets = async () => {
            try {
                const response = await axios.get('/api/projets');
                dashboardData.projets = response.data;
            } catch (err) {
                dashboardData.projets = [];
            }
        };

        const fetchMesStagiaires = async () => {
            try {
                const response = await axios.get('/api/mes-stagiaires');
                dashboardData.mesStagiaires = response.data;
            } catch (err) {
                dashboardData.mesStagiaires = [];
            }
        };

        const fetchMonProjet = async () => {
            try {
                const response = await axios.get('/api/affectation-projet-stagiaire');
                dashboardData.monProjet = response.data.projet ? response.data : null;
            } catch (err) {
                dashboardData.monProjet = null;
            }
        };

        // Chatbot methods
        const sendMessage = async () => {
            if (!chat.newMessage.trim() || loading.value) return;
            
            const messageText = chat.newMessage.trim();
            const userMsgId = Date.now();
            
            chat.messages.push({ 
                id: userMsgId, 
                type: 'user', 
                text: messageText,
                timestamp: new Date()
            });
            
            chat.newMessage = '';
            loading.value = true;
            
            try {
                const { data } = await axios.post('/api/ask', { question: messageText });
                const botId = Date.now() + 1;
                
                chat.messages.push({ 
                    id: botId, 
                    type: 'bot', 
                    text: data.response,
                    meta: data.meta,
                    originQuestion: messageText,
                    timestamp: new Date()
                });
                
                if (data.suggestions && data.suggestions.length) {
                    chat.lastSuggestions = data.suggestions;
                }
                
                // Auto scroll to bottom
                setTimeout(() => {
                    const messagesContainer = document.querySelector('.chat-messages');
                    if (messagesContainer) {
                        messagesContainer.scrollTop = messagesContainer.scrollHeight;
                    }
                }, 100);
                
            } catch (err) {
                const botId = Date.now() + 2;
                chat.messages.push({ 
                    id: botId, 
                    type: 'bot', 
                    text: "Désolé, une erreur s'est produite lors du traitement de votre demande.",
                    timestamp: new Date()
                });
            } finally {
                loading.value = false;
            }
        };

        const sendFeedback = async (messageObj, useful) => {
            if (!messageObj || messageObj.type !== 'bot' || chat.feedbackState[messageObj.id]) return;
            
            try {
                await axios.post('/api/chatbot/feedback', {
                    question: messageObj.originQuestion || '',
                    answer: messageObj.text,
                    useful: !!useful,
                    meta: messageObj.meta || null
                });
                chat.feedbackState[messageObj.id] = { sent: true, useful };
            } catch (err) {
                chat.feedbackState[messageObj.id] = { sent: true, useful: null, error: true };
            }
        };

        const fetchChatbotStats = async () => {
            try {
                ui.showChatbotStats = true;
                chat.statsLoading = true;
                const { data } = await axios.get('/api/chatbot/stats');
                chat.stats = data;
            } catch (err) {
                chat.stats = { error: true };
            } finally {
                chat.statsLoading = false;
            }
        };

        const loadInitialSuggestions = async () => {
            try {
                const { data } = await axios.get('/api/chatbot/suggestions');
                chat.initialSuggestions = data.suggestions || [];
            } catch (err) {
                chat.initialSuggestions = [];
            }
        };

        // Computed properties
        const chatbotHitRate = computed(() => {
            if (!chat.stats || !chat.stats.total_queries) return '0.0';
            return ((chat.stats.hits / chat.stats.total_queries) * 100).toFixed(1);
        });

        const chatbotLowRate = computed(() => {
            if (!chat.stats || !chat.stats.total_queries) return '0.0';
            return ((chat.stats.low_confidence / chat.stats.total_queries) * 100).toFixed(1);
        });

        const confidenceLabel = (sim) => {
            if (sim === undefined || sim === null) return '';
            if (sim >= 0.60) return 'Confiance élevée';
            if (sim >= 0.40) return 'Confiance moyenne';
            if (sim >= 0.25) return 'Confiance faible';
            return 'Confiance très faible';
        };

        const formatDate = (timestamp) => {
            if (!timestamp) return '';
            try {
                return new Date(timestamp).toLocaleString();
            } catch (e) {
                return timestamp;
            }
        };

        const getUserInitials = (name) => {
            if (!name) return '?';
            return name.split(' ').map(n => n[0]).join('').substring(0, 2).toUpperCase();
        };

        // Lifecycle
        onMounted(() => {
            checkAuth();
            loadInitialSuggestions();
        });

        // Watchers
        watch(() => user.role, (newRole) => {
            if (newRole) {
                fetchDashboardData();
            }
        });

        return {
            // Theme
            theme,
            toggleTheme,
            applyTheme,
            
            // Authentication
            isAuthenticated,
            isLogin,
            showForgot,
            loading,
            error,
            success,
            form,
            forgotEmail,
            forgotSuccess,
            forgotError,
            validationErrors,
            user,
            
            // Dashboard data
            dashboardData,
            forms,
            ui,
            chat,
            
            // Methods
            validateField,
            login,
            register,
            logout,
            forgotPassword,
            fetchDashboardData,
            createAffectation,
            deleteAffectation,
            createProjet,
            editProjet,
            deleteProjet,
            resetProjetForm,
            submitAttestationRequest,
            resetAttestationForm,
            deleteAttestation,
            
            // Chatbot
            sendMessage,
            sendFeedback,
            fetchChatbotStats,
            
            // Computed
            chatbotHitRate,
            chatbotLowRate,
            confidenceLabel,
            formatDate,
            getUserInitials
        };
    },
    
    template: `
        <!-- Theme Toggle -->
        <div class="theme-toggle no-print" @click="toggleTheme">
            <span v-if="theme === 'dark'">🌜</span>
            <span v-else>🌞</span>
            <span>{{ theme === 'dark' ? 'Sombre' : 'Clair' }}</span>
        </div>

        <!-- Authentication Page -->
        <div v-if="!isAuthenticated" class="auth-page">
            <div class="auth-card">
                <div class="auth-header">
                    <h1>
                        <i class="fas fa-robot"></i>
                        ChatBot Pro
                    </h1>
                    <p>Plateforme IA Professionnelle</p>
                </div>
                
                <div class="auth-body">
                    <!-- Forgot Password Form -->
                    <div v-if="showForgot">
                        <div v-if="forgotSuccess" class="alert alert--success">{{ forgotSuccess }}</div>
                        <div v-if="forgotError" class="alert alert--danger">{{ forgotError }}</div>
                        
                        <div class="form-group">
                            <label class="form-label" for="forgot-email">Adresse Email</label>
                            <input 
                                id="forgot-email"
                                type="email"
                                v-model="forgotEmail"
                                class="form-input"
                                placeholder="Saisissez votre adresse email"
                                required
                            >
                        </div>
                        
                        <button 
                            type="button"
                            @click="forgotPassword"
                            :disabled="loading"
                            class="btn btn--primary w-full"
                        >
                            <span v-if="loading" class="loading-spinner"></span>
                            {{ loading ? 'Envoi...' : 'Envoyer le lien de réinitialisation' }}
                        </button>
                    </div>

                    <!-- Login/Register Form -->
                    <div v-else>
                        <div v-if="error" class="alert alert--danger">{{ error }}</div>
                        <div v-if="success" class="alert alert--success">{{ success }}</div>
                        
                        <form @submit.prevent="isLogin ? login() : register()">
                            <!-- Role Selection for Registration -->
                            <div v-if="!isLogin" class="form-group">
                                <label class="form-label" for="role">Rôle</label>
                                <select id="role" v-model="form.role" class="form-input form-select">
                                    <option value="stagiaire">Stagiaire</option>
                                    <option value="encadrant">Encadrant</option>
                                    <option value="RH">Ressources Humaines</option>
                                </select>
                            </div>

                            <!-- Username -->
                            <div class="form-group">
                                <label class="form-label" for="username">Nom d&apos;utilisateur</label>
                                <input 
                                    id="username"
                                    type="text"
                                    v-model="form.username"
                                    @input="validateField('username', form.username)"
                                    :class="['form-input', { 'form-input--error': validationErrors.username }]"
                                    placeholder="Saisissez votre nom d&apos;utilisateur"
                                    required
                                >
                                <div v-if="validationErrors.username" class="form-error">
                                    {{ validationErrors.username }}
                                </div>
                            </div>

                            <!-- Email (Registration only) -->
                            <div v-if="!isLogin" class="form-group">
                                <label class="form-label" for="email">Adresse Email</label>
                                <input 
                                    id="email"
                                    type="email"
                                    v-model="form.email"
                                    @input="validateField('email', form.email)"
                                    :class="['form-input', { 'form-input--error': validationErrors.email }]"
                                    placeholder="exemple@email.com"
                                    required
                                >
                                <div v-if="validationErrors.email" class="form-error">
                                    {{ validationErrors.email }}
                                </div>
                            </div>

                            <!-- Password -->
                            <div class="form-group">
                                <label class="form-label" for="password">Mot de passe</label>
                                <input 
                                    id="password"
                                    type="password"
                                    v-model="form.password"
                                    @input="validateField('password', form.password)"
                                    :class="['form-input', { 'form-input--error': validationErrors.password }]"
                                    placeholder="••••••••"
                                    required
                                >
                                <div v-if="validationErrors.password" class="form-error">
                                    {{ validationErrors.password }}
                                </div>
                            </div>

                            <!-- Submit Button -->
                            <button 
                                type="submit"
                                :disabled="loading"
                                class="btn btn--primary w-full btn--lg"
                            >
                                <span v-if="loading" class="loading-spinner"></span>
                                {{ loading ? 'Traitement...' : (isLogin ? 'Se connecter' : "Créer un compte") }}
                            </button>
                        </form>
                    </div>
                </div>
                
                <div class="auth-footer">
                    <div v-if="!showForgot">
                        <p class="text-center mb-4">
                            <a href="#" 
                               @click.prevent="isLogin = !isLogin; error = ''; success = ''; Object.keys(validationErrors).forEach(key => validationErrors[key] = '')"
                               class="text-primary">
                                {{ isLogin ? "Besoin d'un compte ? S'inscrire" : "Déjà un compte ? Se connecter" }}
                            </a>
                        </p>
                        <p class="text-center">
                            <a href="#" @click.prevent="showForgot = true" class="text-secondary text-sm">
                                Mot de passe oublié ?
                            </a>
                        </p>
                    </div>
                    <div v-else>
                        <p class="text-center">
                            <a href="#" @click.prevent="showForgot = false" class="text-primary">
                                Retour à la connexion
                            </a>
                        </p>
                    </div>
                </div>
            </div>
        </div>

        <!-- Main Application -->
        <div v-else class="app-container">
            <!-- App Layout -->
            <div class="app-layout">
                <!-- Sidebar -->
                <aside class="app-sidebar">
                    <div class="sidebar-header">
                        <div class="sidebar-brand">
                            <i class="fas fa-robot"></i>
                            ChatBot Pro
                        </div>
                        <p class="sidebar-subtitle">Plateforme IA Professionnelle</p>
                    </div>
                    
                    <div class="user-profile">
                        <div class="user-avatar">
                            {{ getUserInitials(user.username) }}
                        </div>
                        <h3 class="user-name">{{ user.username }}</h3>
                        <p class="user-email">{{ user.email }}</p>
                        <span :class="['user-role', 'user-role--' + user.role]">
                            {{ user.role }}
                        </span>
                        
                        <div class="flex flex-col gap-2 mt-6">
                            <button 
                                @click="fetchChatbotStats()"
                                class="btn btn--secondary btn--sm w-full"
                            >
                                <i class="fas fa-chart-bar"></i>
                                Statistiques Chatbot
                            </button>
                            <button 
                                @click="logout"
                                class="btn btn--danger btn--sm w-full"
                            >
                                <i class="fas fa-sign-out-alt"></i>
                                Se déconnecter
                            </button>
                        </div>
                    </div>
                </aside>

                <!-- Main Content -->
                <main class="app-main">
                    <!-- RH Dashboard -->
                    <div v-if="user.role === 'RH'" class="animate-fade-in">
                        <h1 class="flex items-center gap-4 mb-8">
                            <i class="fas fa-users-cog text-brand-primary"></i>
                            Tableau de bord RH
                        </h1>

                        <!-- Attestations Management -->
                        <div class="card card--elevated">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-certificate"></i>
                                    Attestations de Stage
                                </h2>
                            </div>
                            <div class="card-body">
                                <div class="table-container">
                                    <table class="table">
                                        <thead>
                                            <tr>
                                                <th>Stagiaire</th>
                                                <th>Sujet</th>
                                                <th>Période</th>
                                                <th>Statut</th>
                                                <th>Commentaire RH</th>
                                                <th>Actions</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr v-for="attestation in dashboardData.attestationsStage" :key="attestation.id">
                                                <td class="font-medium">{{ attestation.stagiaire_username }}</td>
                                                <td>{{ attestation.sujet }}</td>
                                                <td class="text-sm">{{ attestation.date_debut }} → {{ attestation.date_fin }}</td>
                                                <td>
                                                    <span v-if="attestation.statut === 'en attente'" class="badge badge--warning">En attente</span>
                                                    <span v-else-if="attestation.statut === 'émise'" class="badge badge--success">Émise</span>
                                                    <span v-else class="badge badge--danger">Rejetée</span>
                                                </td>
                                                <td class="text-sm text-secondary">{{ attestation.commentaire_rh || '-' }}</td>
                                                <td>
                                                    <div class="flex gap-2">
                                                        <button class="btn btn--sm btn--outline" title="Télécharger PDF">
                                                            <i class="fas fa-file-pdf"></i>
                                                        </button>
                                                        <button @click="deleteAttestation(attestation.id)" class="btn btn--sm btn--danger" title="Supprimer">
                                                            <i class="fas fa-trash"></i>
                                                        </button>
                                                    </div>
                                                </td>
                                            </tr>
                                            <tr v-if="dashboardData.attestationsStage.length === 0">
                                                <td colspan="6" class="text-center text-tertiary">Aucune attestation trouvée</td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        </div>

                        <!-- Student-Supervisor Assignments -->
                        <div class="card">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-user-plus"></i>
                                    Affectations Stagiaire-Encadrant
                                </h2>
                            </div>
                            <div class="card-body">
                                <form @submit.prevent="createAffectation()" class="flex gap-4 items-end mb-6">
                                    <div class="form-group flex-1 mb-0">
                                        <label class="form-label">Stagiaire</label>
                                        <select v-model="forms.affectation.stagiaire_id" class="form-input form-select">
                                            <option value="">Sélectionner un stagiaire</option>
                                            <option v-for="student in dashboardData.students" :key="student.id" :value="student.id">
                                                {{ student.username }} ({{ student.email }})
                                            </option>
                                        </select>
                                    </div>
                                    <div class="form-group flex-1 mb-0">
                                        <label class="form-label">Encadrant</label>
                                        <select v-model="forms.affectation.encadrant_id" class="form-input form-select">
                                            <option value="">Sélectionner un encadrant</option>
                                            <option v-for="supervisor in dashboardData.encadrants" :key="supervisor.id" :value="supervisor.id">
                                                {{ supervisor.username }} ({{ supervisor.email }})
                                            </option>
                                        </select>
                                    </div>
                                    <button type="submit" class="btn btn--success">
                                        <i class="fas fa-link"></i>
                                        Affecter
                                    </button>
                                </form>

                                <div class="table-container">
                                    <table class="table">
                                        <thead>
                                            <tr>
                                                <th>Stagiaire</th>
                                                <th>Encadrant</th>
                                                <th>Actions</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr v-for="assignment in dashboardData.affectations" :key="assignment.id">
                                                <td class="font-medium">{{ assignment.stagiaire_username }}</td>
                                                <td class="font-medium">{{ assignment.encadrant_username }}</td>
                                                <td>
                                                    <button @click="deleteAffectation(assignment.id)" class="btn btn--sm btn--danger">
                                                        <i class="fas fa-unlink"></i>
                                                        Désaffecter
                                                    </button>
                                                </td>
                                            </tr>
                                            <tr v-if="dashboardData.affectations.length === 0">
                                                <td colspan="3" class="text-center text-tertiary">Aucune affectation trouvée</td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        </div>

                        <!-- User Lists -->
                        <div class="flex gap-8 mb-8">
                            <!-- Students -->
                            <div class="card flex-1">
                                <div class="card-header">
                                    <h3 class="card-title">
                                        <i class="fas fa-graduation-cap"></i>
                                        Stagiaires ({{ dashboardData.students.length }})
                                    </h3>
                                </div>
                                <div class="card-body">
                                    <div v-if="dashboardData.students.length === 0" class="text-center text-tertiary py-8">
                                        <i class="fas fa-users text-4xl mb-4 opacity-50"></i>
                                        <p>Aucun stagiaire inscrit</p>
                                    </div>
                                    <div v-else class="flex flex-col gap-3">
                                        <div v-for="student in dashboardData.students" :key="student.id" 
                                             class="flex items-center justify-between p-4 bg-surface-1 rounded-lg border">
                                            <div>
                                                <div class="font-medium">{{ student.username }}</div>
                                                <div class="text-sm text-secondary">{{ student.email }}</div>
                                            </div>
                                            <div class="flex gap-2">
                                                <button class="btn btn--sm btn--outline">
                                                    <i class="fas fa-edit"></i>
                                                </button>
                                                <button class="btn btn--sm btn--danger">
                                                    <i class="fas fa-trash"></i>
                                                </button>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>

                            <!-- Supervisors -->
                            <div class="card flex-1">
                                <div class="card-header">
                                    <h3 class="card-title">
                                        <i class="fas fa-chalkboard-teacher"></i>
                                        Encadrants ({{ dashboardData.encadrants.length }})
                                    </h3>
                                </div>
                                <div class="card-body">
                                    <div v-if="dashboardData.encadrants.length === 0" class="text-center text-tertiary py-8">
                                        <i class="fas fa-user-tie text-4xl mb-4 opacity-50"></i>
                                        <p>Aucun encadrant inscrit</p>
                                    </div>
                                    <div v-else class="flex flex-col gap-3">
                                        <div v-for="supervisor in dashboardData.encadrants" :key="supervisor.id" 
                                             class="flex items-center justify-between p-4 bg-surface-1 rounded-lg border">
                                            <div>
                                                <div class="font-medium">{{ supervisor.username }}</div>
                                                <div class="text-sm text-secondary">{{ supervisor.email }}</div>
                                            </div>
                                            <div class="flex gap-2">
                                                <button class="btn btn--sm btn--outline">
                                                    <i class="fas fa-edit"></i>
                                                </button>
                                                <button class="btn btn--sm btn--danger">
                                                    <i class="fas fa-trash"></i>
                                                </button>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- Supervisor Dashboard -->
                    <div v-else-if="user.role === 'encadrant'" class="animate-fade-in">
                        <h1 class="flex items-center gap-4 mb-8">
                            <i class="fas fa-project-diagram text-brand-primary"></i>
                            Tableau de bord Encadrant
                        </h1>

                        <!-- Projects Management -->
                        <div class="card card--elevated">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-tasks"></i>
                                    Mes Projets
                                </h2>
                                <button @click="ui.showProjetModal = true; ui.projetModalMode = 'create'; resetProjetForm()" class="btn btn--primary">
                                    <i class="fas fa-plus"></i>
                                    Nouveau Projet
                                </button>
                            </div>
                            <div class="card-body">
                                <div v-if="dashboardData.projets.length === 0" class="text-center py-12">
                                    <i class="fas fa-folder-open text-6xl mb-6 text-gray-300"></i>
                                    <h3 class="text-xl font-semibold mb-4 text-secondary">Aucun projet encore</h3>
                                    <p class="text-tertiary mb-6">Créez votre premier projet pour commencer</p>
                                    <button @click="ui.showProjetModal = true; ui.projetModalMode = 'create'; resetProjetForm()" class="btn btn--primary">
                                        <i class="fas fa-plus"></i>
                                        Créer un Projet
                                    </button>
                                </div>
                                <div v-else class="grid gap-6">
                                    <div v-for="project in dashboardData.projets" :key="project.id" 
                                         class="card card--interactive">
                                        <div class="card-header">
                                            <h3 class="card-title">{{ project.titre }}</h3>
                                            <div class="flex gap-2">
                                                <span class="badge badge--info">{{ project.type }}</span>
                                                <button @click="editProjet(project)" class="btn btn--sm btn--outline">
                                                    <i class="fas fa-edit"></i>
                                                </button>
                                                <button @click="deleteProjet(project.id)" class="btn btn--sm btn--danger">
                                                    <i class="fas fa-trash"></i>
                                                </button>
                                            </div>
                                        </div>
                                        <div class="card-body">
                                            <p class="text-secondary mb-4">{{ project.objet }}</p>
                                            <div class="flex items-center gap-4 text-sm text-tertiary">
                                                <span><i class="fas fa-tools mr-2"></i>{{ project.outils }}</span>
                                                <span><i class="fas fa-calendar mr-2"></i>{{ formatDate(project.created_at) }}</span>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <!-- Student Assignment -->
                        <div class="card">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-user-friends"></i>
                                    Mes Stagiaires ({{ dashboardData.mesStagiaires.length }})
                                </h2>
                            </div>
                            <div class="card-body">
                                <div v-if="dashboardData.mesStagiaires.length === 0" class="text-center text-tertiary py-8">
                                    <i class="fas fa-user-graduate text-4xl mb-4 opacity-50"></i>
                                    <p>Aucun stagiaire affecté</p>
                                </div>
                                <div v-else class="grid gap-4">
                                    <div v-for="student in dashboardData.mesStagiaires" :key="student.id" 
                                         class="flex items-center justify-between p-4 bg-surface-1 rounded-lg border">
                                        <div class="flex items-center gap-4">
                                            <div class="w-12 h-12 rounded-full bg-gradient-brand flex items-center justify-center text-white font-semibold">
                                                {{ getUserInitials(student.username) }}
                                            </div>
                                            <div>
                                                <div class="font-medium">{{ student.username }}</div>
                                                <div class="text-sm text-secondary">{{ student.email }}</div>
                                            </div>
                                        </div>
                                        <div class="flex gap-2">
                                            <button class="btn btn--sm btn--secondary">
                                                <i class="fas fa-tasks"></i>
                                                Affecter Projet
                                            </button>
                                            <button class="btn btn--sm btn--outline">
                                                <i class="fas fa-eye"></i>
                                                Voir Détails
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- Student Dashboard -->
                    <div v-else-if="user.role === 'stagiaire'" class="animate-fade-in">
                        <h1 class="flex items-center gap-4 mb-8">
                            <i class="fas fa-user-graduate text-brand-primary"></i>
                            Tableau de bord Stagiaire
                        </h1>

                        <!-- My Project -->
                        <div class="card card--elevated">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-project-diagram"></i>
                                    Mon Projet
                                </h2>
                            </div>
                            <div class="card-body">
                                <div v-if="!dashboardData.monProjet" class="text-center py-12">
                                    <i class="fas fa-folder text-6xl mb-6 text-gray-300"></i>
                                    <h3 class="text-xl font-semibold mb-4 text-secondary">Aucun projet affecté</h3>
                                    <p class="text-tertiary">Contactez votre encadrant ou les RH pour l&apos;affectation d&apos;un projet</p>
                                </div>
                                <div v-else class="bg-gradient-surface p-6 rounded-xl border">
                                    <div class="flex items-start justify-between mb-4">
                                        <div>
                                            <h3 class="text-xl font-semibold mb-2">{{ dashboardData.monProjet.projet.titre }}</h3>
                                            <span class="badge badge--info">{{ dashboardData.monProjet.projet.type }}</span>
                                        </div>
                                        <div class="text-right text-sm text-secondary">
                                            <div><strong>Encadrant:</strong> {{ dashboardData.monProjet.encadrant_username }}</div>
                                            <div>{{ dashboardData.monProjet.encadrant_email }}</div>
                                        </div>
                                    </div>
                                    <p class="text-secondary mb-4">{{ dashboardData.monProjet.projet.objet }}</p>
                                    <div class="flex items-center gap-4 text-sm text-tertiary">
                                        <span><i class="fas fa-tools mr-2"></i>{{ dashboardData.monProjet.projet.outils }}</span>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <!-- Certificate Request -->
                        <div class="card">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-certificate"></i>
                                    Demander une Attestation de Stage
                                </h2>
                            </div>
                            <div class="card-body">
                                <form @submit.prevent="submitAttestationRequest()" class="grid gap-6">
                                    <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                                        <div class="form-group">
                                            <label class="form-label">Organisation</label>
                                            <input 
                                                v-model="forms.attestation.organisation"
                                                type="text"
                                                class="form-input"
                                                placeholder="Nom de l&apos;organisation"
                                                required
                                            >
                                        </div>
                                        <div class="form-group">
                                            <label class="form-label">Sujet du Stage</label>
                                            <input 
                                                v-model="forms.attestation.sujet"
                                                type="text"
                                                class="form-input"
                                                placeholder="Sujet ou thème"
                                                required
                                            >
                                        </div>
                                        <div class="form-group">
                                            <label class="form-label">Date de Début</label>
                                            <input 
                                                v-model="forms.attestation.date_debut"
                                                type="date"
                                                class="form-input"
                                                required
                                            >
                                        </div>
                                        <div class="form-group">
                                            <label class="form-label">Date de Fin</label>
                                            <input 
                                                v-model="forms.attestation.date_fin"
                                                type="date"
                                                class="form-input"
                                                required
                                            >
                                        </div>
                                        <div class="form-group">
                                            <label class="form-label">Nom de l&apos;Encadrant</label>
                                            <input 
                                                v-model="forms.attestation.encadrant_nom"
                                                type="text"
                                                class="form-input"
                                                placeholder="Nom complet de l&apos;encadrant"
                                                required
                                            >
                                        </div>
                                        <div class="form-group">
                                            <label class="form-label">Fonction de l&apos;Encadrant</label>
                                            <input 
                                                v-model="forms.attestation.encadrant_fonction"
                                                type="text"
                                                class="form-input"
                                                placeholder="Poste de l&apos;encadrant"
                                            >
                                        </div>
                                        </div>
                                    </div>
                                    
                                    <div class="flex gap-4">
                                        <button type="submit" class="btn btn--primary" :disabled="loading">
                                            <i class="fas fa-paper-plane"></i>
                                            {{ loading ? 'Envoi...' : 'Envoyer la Demande' }}
                                        </button>
                                        <button type="button" class="btn btn--secondary">
                                            <i class="fas fa-eye"></i>
                                            Aperçu
                                        </button>
                                        <button type="button" @click="resetAttestationForm()" class="btn btn--outline">
                                            <i class="fas fa-redo"></i>
                                            Réinitialiser
                                        </button>
                                    </div>
                                </form>
                            </div>
                        </div>

                        <!-- My Certificate Requests -->
                        <div class="card">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-list"></i>
                                    Mes Demandes d&apos;Attestation
                                </h2>
                            </div>
                            <div class="card-body">
                                <div v-if="dashboardData.attestationsStage.length === 0" class="text-center text-tertiary py-8">
                                    <i class="fas fa-file-alt text-4xl mb-4 opacity-50"></i>
                                    <p>Aucune demande d&apos;attestation</p>
                                </div>
                                <div v-else class="table-container">
                                    <table class="table">
                                        <thead>
                                            <tr>
                                                <th>Sujet</th>
                                                <th>Période</th>
                                                <th>Statut</th>
                                                <th>Commentaire RH</th>
                                                <th>Actions</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr v-for="attestation in dashboardData.attestationsStage" :key="attestation.id">
                                                <td class="font-medium">{{ attestation.sujet }}</td>
                                                <td class="text-sm">{{ attestation.date_debut }} → {{ attestation.date_fin }}</td>
                                                <td>
                                                    <span v-if="attestation.statut === 'en attente'" class="badge badge--warning">En attente</span>
                                                    <span v-else-if="attestation.statut === 'émise'" class="badge badge--success">Émise</span>
                                                    <span v-else class="badge badge--danger">Rejetée</span>
                                                </td>
                                                <td class="text-sm text-secondary">{{ attestation.commentaire_rh || '-' }}</td>
                                                <td>
                                                    <div class="flex gap-2">
                                                        <button class="btn btn--sm btn--outline" title="Télécharger PDF">
                                                            <i class="fas fa-download"></i>
                                                        </button>
                                                        <button v-if="attestation.statut === 'en attente'" @click="deleteAttestation(attestation.id)" class="btn btn--sm btn--danger" title="Supprimer">
                                                            <i class="fas fa-trash"></i>
                                                        </button>
                                                    </div>
                                                </td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- Chatbot Section (Common to all roles) -->
                    <div class="chat-container">
                        <div class="card card--elevated">
                            <div class="card-header">
                                <h2 class="card-title">
                                    <i class="fas fa-robot"></i>
                                    Assistant IA
                                </h2>
                            </div>
                            
                            <div class="chat-messages" v-if="chat.messages.length > 0">
                                <div v-for="message in chat.messages" :key="message.id" 
                                     :class="['chat-message', message.type === 'user' ? 'chat-message--user' : 'chat-message--bot']">
                                    {{ message.text }}
                                    
                                    <!-- Bot message metadata -->
                                    <div v-if="message.type === 'bot' && message.meta" class="mt-2 text-xs opacity-70">
                                        <span v-if="message.meta.mode">{{ message.meta.mode }}</span>
                                        <span v-if="message.meta.top_similarity !== undefined">
                                            • {{ confidenceLabel(message.meta.top_similarity) }} ({{ (message.meta.top_similarity * 100).toFixed(1) }}%)
                                        </span>
                                        <span v-if="message.meta.latency_ms"> • {{ message.meta.latency_ms }}ms</span>
                                    </div>
                                    
                                    <!-- Feedback buttons for bot messages -->
                                    <div v-if="message.type === 'bot' && !chat.feedbackState[message.id]" class="flex gap-2 mt-3">
                                        <button 
                                            @click="sendFeedback(message, true)"
                                            class="btn btn--sm btn--ghost"
                                            title="Utile"
                                        >
                                            <i class="fas fa-thumbs-up"></i>
                                        </button>
                                        <button 
                                            @click="sendFeedback(message, false)"
                                            class="btn btn--sm btn--ghost"
                                            title="Pas utile"
                                        >
                                            <i class="fas fa-thumbs-down"></i>
                                        </button>
                                    </div>
                                    
                                    <!-- Feedback confirmation -->
                                    <div v-else-if="chat.feedbackState[message.id]" class="text-xs mt-2 opacity-60">
                                        <span v-if="chat.feedbackState[message.id].error">Commentaire non enregistré</span>
                                        <span v-else>
                                            Merci pour votre retour 
                                            ({{ chat.feedbackState[message.id].useful ? 'utile' : 'pas utile' }})
                                        </span>
                                    </div>
                                </div>
                            </div>
                            
                            <!-- Empty state -->
                            <div v-else class="chat-messages">
                                <div class="text-center py-12">
                                    <i class="fas fa-comments text-6xl mb-6 text-gray-300"></i>
                                    <h3 class="text-xl font-semibold mb-4 text-secondary">Bienvenue sur ChatBot Pro</h3>
                                    <p class="text-tertiary mb-6">Posez-moi des questions sur votre travail, vos projets ou les procédures</p>
                                    
                                    <!-- Initial suggestions -->
                                    <div v-if="chat.initialSuggestions.length" class="flex flex-wrap justify-center gap-2">
                                        <button 
                                            v-for="suggestion in chat.initialSuggestions.slice(0, 4)" 
                                            :key="suggestion"
                                            @click="chat.newMessage = suggestion; sendMessage()"
                                            class="btn btn--sm btn--outline"
                                        >
                                            {{ suggestion }}
                                        </button>
                                    </div>
                                </div>
                            </div>
                            
                            <!-- Suggestions from last response -->
                            <div v-if="chat.lastSuggestions.length" class="px-6 py-4 border-t border-light bg-surface-1">
                                <div class="text-sm font-medium text-secondary mb-3">Questions suggérées :</div>
                                <div class="flex flex-wrap gap-2">
                                    <button 
                                        v-for="suggestion in chat.lastSuggestions" 
                                        :key="suggestion"
                                        @click="chat.newMessage = suggestion; sendMessage()"
                                        class="btn btn--sm btn--ghost"
                                    >
                                        {{ suggestion }}
                                    </button>
                                </div>
                            </div>
                            
                            <div class="chat-input-container">
                                <div class="chat-input">
                                    <textarea 
                                        v-model="chat.newMessage"
                                        @keyup.enter.prevent="sendMessage"
                                        placeholder="Tapez votre message ici..."
                                        :disabled="loading"
                                        class="form-input form-textarea"
                                        style="min-height: 60px; max-height: 120px;"
                                    ></textarea>
                                    <button 
                                        @click="sendMessage"
                                        :disabled="loading || !chat.newMessage.trim()"
                                        class="btn btn--primary"
                                    >
                                        <span v-if="loading" class="loading-spinner"></span>
                                        <i v-else class="fas fa-paper-plane"></i>
                                        {{ loading ? 'Envoi...' : 'Envoyer' }}
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </main>
            </div>
        </div>

        <!-- Chatbot Stats Modal -->
        <div v-if="ui.showChatbotStats" class="modal-overlay" @click.self="ui.showChatbotStats = false">
            <div class="modal" style="max-width: 600px;">
                <div class="modal-header">
                    <h2 class="modal-title">
                        <i class="fas fa-chart-bar"></i>
                        Statistiques du Chatbot
                    </h2>
                    <button @click="ui.showChatbotStats = false" class="btn btn--sm btn--ghost">
                        <i class="fas fa-times"></i>
                    </button>
                </div>
                <div class="modal-body">
                    <div v-if="chat.statsLoading" class="py-8">
                        <div class="loading-skeleton h-4 mb-4"></div>
                        <div class="loading-skeleton h-4 w-3/4 mb-4"></div>
                        <div class="loading-skeleton h-4 w-1/2"></div>
                    </div>
                    <div v-else-if="chat.stats && !chat.stats.error">
                        <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                            <div class="bg-surface-1 p-4 rounded-lg text-center">
                                <div class="text-2xl font-bold text-brand-primary">{{ chat.stats.total_queries }}</div>
                                <div class="text-sm text-secondary">Requêtes Totales</div>
                            </div>
                            <div class="bg-surface-1 p-4 rounded-lg text-center">
                                <div class="text-2xl font-bold text-success">{{ chat.stats.hits }}</div>
                                <div class="text-sm text-secondary">Réussies</div>
                                <div class="text-xs text-tertiary">{{ chatbotHitRate }}%</div>
                            </div>
                            <div class="bg-surface-1 p-4 rounded-lg text-center">
                                <div class="text-2xl font-bold text-warning">{{ chat.stats.low_confidence }}</div>
                                <div class="text-sm text-secondary">Confiance Faible</div>
                                <div class="text-xs text-tertiary">{{ chatbotLowRate }}%</div>
                            </div>
                            <div class="bg-surface-1 p-4 rounded-lg text-center">
                                <div class="text-2xl font-bold text-info">{{ chat.stats.avg_latency_ms }}</div>
                                <div class="text-sm text-secondary">Latence Moy.</div>
                                <div class="text-xs text-tertiary">millisecondes</div>
                            </div>
                        </div>
                        
                        <div v-if="chat.stats.by_role && Object.keys(chat.stats.by_role).length">
                            <h4 class="font-semibold mb-4">Requêtes par Rôle</h4>
                            <div class="flex gap-4">
                                <div v-for="(count, role) in chat.stats.by_role" :key="role" 
                                     class="bg-surface-1 p-4 rounded-lg flex-1 text-center">
                                    <div class="text-lg font-semibold">{{ count }}</div>
                                    <div class="text-sm text-secondary capitalize">{{ role }}</div>
                                </div>
                            </div>
                        </div>
                        
                        <div class="text-xs text-tertiary mt-6">
                            Réussie = réponse non-vide / mode valide. Confiance faible = similarité < 0.30 ou échec de correspondance RH.
                        </div>
                    </div>
                    <div v-else class="text-center py-8">
                        <i class="fas fa-exclamation-triangle text-4xl mb-4 text-warning"></i>
                        <p class="text-secondary">Impossible de charger les statistiques du chatbot</p>
                    </div>
                </div>
            </div>
        </div>

        <!-- Project Modal -->
        <div v-if="ui.showProjetModal" class="modal-overlay" @click.self="ui.showProjetModal = false">
            <div class="modal" style="max-width: 600px;">
                <div class="modal-header">
                    <h2 class="modal-title">
                        <i class="fas fa-project-diagram"></i>
                        {{ ui.projetModalMode === 'create' ? "Créer un Projet" : "Modifier le Projet" }}
                    </h2>
                    <button @click="ui.showProjetModal = false" class="btn btn--sm btn--ghost">
                        <i class="fas fa-times"></i>
                    </button>
                </div>
                <div class="modal-body">
                    <form @submit.prevent="createProjet()" class="space-y-4">
                        <div class="form-group">
                            <label class="form-label">Type de Projet *</label>
                            <select v-model="forms.projet.type" class="form-input form-select" required>
                                <option value="">Sélectionner un type</option>
                                <option value="Développement Web">Développement Web</option>
                                <option value="Application Mobile">Application Mobile</option>
                                <option value="Data Science">Data Science</option>
                                <option value="Intelligence Artificielle">Intelligence Artificielle</option>
                                <option value="Cybersécurité">Cybersécurité</option>
                                <option value="DevOps">DevOps</option>
                                <option value="Autre">Autre</option>
                            </select>
                        </div>

                        <div class="form-group">
                            <label class="form-label">Titre du Projet *</label>
                            <input 
                                v-model="forms.projet.titre"
                                type="text"
                                class="form-input"
                                placeholder="Titre du projet"
                                required
                            >
                        </div>

                        <div class="form-group">
                            <label class="form-label">Description / Objectif *</label>
                            <textarea 
                                v-model="forms.projet.objet"
                                class="form-input form-textarea"
                                placeholder="Description détaillée du projet et de ses objectifs"
                                rows="4"
                                required
                            ></textarea>
                        </div>

                        <div class="form-group">
                            <label class="form-label">Outils / Technologies</label>
                            <input 
                                v-model="forms.projet.outils"
                                type="text"
                                class="form-input"
                                placeholder="Ex: Python, React, PostgreSQL, Docker..."
                            >
                        </div>

                        <div class="flex gap-4 pt-4">
                            <button type="submit" class="btn btn--primary" :disabled="loading">
                                <span v-if="loading" class="loading-spinner"></span>
                                <i v-else class="fas fa-save"></i>
                                {{ loading ? 'Sauvegarde...' : (ui.projetModalMode === 'create' ? 'Créer' : 'Modifier') }}
                            </button>
                            <button type="button" @click="ui.showProjetModal = false" class="btn btn--secondary">
                                <i class="fas fa-times"></i>
                                Annuler
                            </button>
                        </div>
                    </form>
                </div>
            </div>
        </div>
    `
}).mount('#app');