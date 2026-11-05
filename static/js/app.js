axios.defaults.withCredentials = true;

const { createApp, ref, reactive, onMounted, onBeforeUnmount, computed, watch, nextTick } = Vue;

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
        const stored = typeof window !== 'undefined' ? localStorage.getItem('app_theme') : null;
        if (stored) {
            theme.value = stored;
        } else if (typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
            theme.value = 'dark';
        }
        applyTheme();

        // BRANDING & DATES
        const currentYear = new Date().getFullYear();

        // ===== DÉFINITION DE TOUTES LES VARIABLES RÉACTIVES =====
        const pdfFile = ref(null);
        const pdfUploadStatus = ref('');
        const dossierUploaded = ref(false);
        const handlePdfChange = (e) => {
            pdfFile.value = e.target.files[0] || null;
        };
        const uploadPdf = async () => {
            pdfUploadStatus.value = '';
            if (!pdfFile.value) {
                pdfUploadStatus.value = 'Veuillez sélectionner un fichier PDF.';
                return;
            }
            const formData = new FormData();
            formData.append('pdf', pdfFile.value);
            try {
                const res = await axios.post('/api/upload-pdf', formData, {
                    headers: { 'Content-Type': 'multipart/form-data' }
                });
                pdfUploadStatus.value = 'Upload réussi !';
                dossierUploaded.value = true;
                pdfFile.value = null;
            } catch (err) {
                pdfUploadStatus.value = err.response?.data?.error || 'Erreur lors de l\'upload.';
            }
        };

        // ================= ATTESTATIONS DE STAGE =================
        const attestationsStage = ref([]);
        const attestationForm = reactive({
            organisation: '',
            sujet: '',
            type_stage: '',
            date_debut: '',
            date_fin: '',
            cin: '',
            nom: '',
            prenom: ''
        });
        const attestationError = ref('');
        const attestationSuccess = ref('');
        const attestationRHComment = ref('');
        const attestationRHActionId = ref(null);
        const attestationFilter = ref('all');

        // ================= RAPPORT DE STAGE =================
        const rapportFile = ref(null);
        const rapportTitreOption = ref('Version 0');
        const versionOptions = [0, 1, 2];
        const handleRapportFileChange = (e) => { 
            rapportFile.value = e.target.files[0] || null; 
            rapportError.value = '';
            rapportSuccess.value = '';
        };
        const myRapport = ref(null);
        const rapportLoading = ref(false);
        const rapportSubmitting = ref(false);
        const remarqueSubmitting = ref(false);
        const rapportError = ref('');
        const rapportSuccess = ref('');
        const rapportView = ref(null);
        const rapportVersionsParStagiaire = reactive({});
        const projetSelectionParStagiaire = reactive({});
        const projetUpdateLoadingParStagiaire = reactive({});
        const showProjetPickerModal = ref(false);
        const projetPickerStagiaire = ref(null);
        const remarqueText = ref('');
        const remarqueTextStagiaire = ref('');

        // ================= AUTHENTIFICATION =================
        const isAuthenticated = ref(false);
        const isLogin = ref(true);
        const showForgot = ref(false);
        const forgotEmail = ref('');
        const forgotSuccess = ref('');
        const forgotError = ref('');
        const loading = ref(false);
        const error = ref('');
        const success = ref('');
        const confirmDeleteId = ref(null);
        const editType = ref('');
        const showEditModal = ref(false);
        const showEncadrantStagiairesModal = ref(false);
        const encadrantTypeStageFilter = ref('all');
        const stagiairesDisponibles = ref([]);
        
        const user = reactive({
            id: null,
            username: '',
            prenom: '',
            nom: '',
            email: '',
            role: '',
            departement: '',
            fonction: '',
            type_stage: '',
            cin: '',
            phone: '',
            adresse: '',
            created_at: ''
        });

        
        const editUser = reactive({
            id: null,
            username: '',
            email: '',
            role: '',
            departement: '',
            password: '',
            fonction: ''
        });

        const form = reactive({
            nom: '',
            prenom: '',
            username: '',
            email: '',
            password: '',
            role: 'stagiaire',
            type_stage: '',
            cin: '',
            phone: '',
            adresse: '',
            departement: '',
            fonction: ''
        });


        const appNotice = reactive({ type: '', text: '' });
        let appNoticeTimer = null;
        let currentUserRefreshInterval = null;
        const profileDebug = reactive({
            lastSyncAt: '',
            authChecked: false
        });

         const truncateText = (text, maxLength) => {
            if (!text) return '';
            if (text.length <= maxLength) return text;
            return text.substring(0, maxLength) + '...';
        };

        const getPasswordStrength = (password) => {
    if (!password) return 0;
    let score = 0;
    if (password.length >= 8) score += 25;
    if (password.length >= 12) score += 25;
    if (/[A-Z]/.test(password)) score += 17;
    if (/[a-z]/.test(password)) score += 17;
    if (/[0-9]/.test(password)) score += 16;
    if (/[^A-Za-z0-9]/.test(password)) score += 25;
    if (password === '000000' || password === '123456' || password === 'password') score = 0;
    return Math.min(score, 100);
};

const getPasswordColor = (password) => {
    const strength = getPasswordStrength(password);
    if (strength < 30) return '#dc3545';
    if (strength < 60) return '#fd7e14';
    return '#28a745';
};

const getPasswordLabel = (password) => {
    const strength = getPasswordStrength(password);
    if (strength < 30) return 'Faible';
    if (strength < 60) return 'Moyen';
    return 'Fort';
};



        // ===== VALIDATIONS =====
        const validateUsername = (username) => {
            if (!username) return 'Username is required';
            if (username.length < 3) return 'Username must be at least 3 characters';
            if (username.length > 20) return 'Username must be less than 20 characters';
            if (!/^[a-zA-Z0-9_]+$/.test(username)) return 'Username can only contain letters, numbers, and underscores';
            return '';
        };

        const validateEmail = (email) => {
            if (!email) return 'Email is required';
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailRegex.test(email)) return 'Please enter a valid email address';
            return '';
        };

        const validatePassword = (password) => {
            if (!password) return 'Password is required';
            if (password.length < 6) return 'Password must be at least 6 characters';
            if (password.length > 50) return 'Password is too long';
            return '';
        };

        const validateTypeStage = (type_stage) => {
            if (form.role === 'stagiaire' && !type_stage) {
                return 'Le type de stage est requis pour un stagiaire';
            }
            return '';
        };

        const validatePrenom = (prenom) => {
            if (!prenom) return 'Le prénom est requis';
            if (prenom.length < 2) return 'Le prénom doit contenir au moins 2 caractères';
            return '';
        };

        const validateNom = (nom) => {
            if (!nom) return 'Le nom est requis';
            if (nom.length < 2) return 'Le nom doit contenir au moins 2 caractères';
            return '';
        };

        const validationErrors = reactive({
            username: '',
            nom: '',
            prenom: '',
            email: '',
            password: '',
            type_stage: ''
        });

        const validateField = (field, value) => {
            if (field === 'username') {
                validationErrors.username = validateUsername(value);
            } else if (field === 'prenom') {
                validationErrors.prenom = validatePrenom(value);
            } else if (field === 'nom') {
                validationErrors.nom = validateNom(value);
            } else if (field === 'email') {
                validationErrors.email = validateEmail(value);
            } else if (field === 'password') {
                validationErrors.password = validatePassword(value);
            } else if (field === 'type_stage') {
                validationErrors.type_stage = validateTypeStage(value);
            }
        };

        const validateForm = () => {
            validationErrors.username = validateUsername(form.username);
            if (!isLogin.value) {
                validationErrors.email = validateEmail(form.email);
            }
            validationErrors.password = validatePassword(form.password);
            if (form.role === 'stagiaire') {
                validationErrors.type_stage = validateTypeStage(form.type_stage);
            }
            
            const hasErrors = validationErrors.username || 
                             (isLogin.value ? false : validationErrors.email) || 
                             validationErrors.password ||
                             (form.role === 'stagiaire' ? validationErrors.type_stage : false);
            
            return !hasErrors;
        };


        // ===== FILTRES POUR AFFECTATIONS RH =====  // <-- AJOUTEZ ICI
    const affectationsEncadrantFilter = ref('');
    const encadrantsList = computed(() => {
        return encadrants.value || [];
    });
    const resetAffectationFilters = () => {
        affectationsSearch.value = '';
        affectationsEncadrantFilter.value = '';
    };

        // ===== AUTRES VARIABLES =====
        const students = ref([]);
        const encadrants = ref([]);
        const studentsSearch = ref('');
        const studentsDepartementFilter = ref('');
        const studentsTypeStageFilter = ref('');
        const encadrantsSearch = ref('');
        const affectationsSearch = ref('');
        const messages = ref([]);
        const newMessage = ref('');
        const lastAnswerMeta = ref(null);
        const lastSuggestions = ref([]);
        const initialSuggestions = ref([]);
        const autocompleteSuggestions = ref([]);
        const showAutocomplete = ref(false);
        let autocompleteTimer = null;
        const feedbackState = reactive({});
        const isInputFocused = ref(false);
        const chatMessagesContainer = ref(null);
        const chatInputRef = ref(null);
        const monProjet = ref(null);

        const stagiaireProgress = computed(() => {
            const versions = Array.isArray(myRapport.value?.versions) ? myRapport.value.versions : [];
            const submittedVersions = versions.map((version) => Number(version.version));
            const reports = [
                { key: 'rapport-0', label: 'Rapport V0', completed: submittedVersions.includes(0) },
                { key: 'rapport-1', label: 'Rapport V1', completed: submittedVersions.includes(1) },
                { key: 'rapport-2', label: 'Rapport V2', completed: submittedVersions.includes(2) }
            ];
            const steps = [
                { key: 'projet', label: 'Projet affecté', completed: Boolean(monProjet.value?.projet), icon: 'fa-project-diagram', section: 'mon-projet' },
                { key: 'dossier', label: 'Dossier numérique', completed: dossierUploaded.value || pdfUploadStatus.value.includes('réussi'), icon: 'fa-folder-open', section: 'dossier' },
                ...reports.map((report, index) => ({
                    ...report,
                    icon: 'fa-file-alt',
                    section: 'rapport',
                    position: index + 1
                })),
                {
                    key: 'attestation',
                    label: 'Attestation',
                    completed: attestationsStage.value.some((attestation) => ['émise', 'traitée'].includes(attestation.statut)),
                    icon: 'fa-certificate',
                    section: 'attestations'
                }
            ];
            const completedCount = steps.filter((step) => step.completed).length;

            return {
                steps,
                completedCount,
                percentage: Math.round((completedCount / steps.length) * 100)
            };
        });
        const projetLoading = ref(false);
        const affectations = ref([]);
        const affectForm = reactive({ stagiaire_id: '', encadrant_id: '' });
        const affectError = ref('');
        const affectSuccess = ref('');
        const affectLoading = ref(false);
        const encadrantStagiaires = ref([]);
        const encadrantStagiairesLoading = ref(false);
        const encadrantStagiairesError = ref('');
        const encadrantStagiairesSuccess = ref('');
        const stagiairesDisponiblesList = ref([]);
        const selectedStagiaireForEncadrant = ref('');
        const projets = ref([]);
        const projetForm = reactive({ id: null, type: '', titre: '', objet: '', outils: '' });
        const showProjetModal = ref(false);
        const projetModalMode = ref('create');
        const projetError = ref('');
        const projetSuccess = ref('');
        const projetSaving = ref(false);
        const projetDeleting = ref(false);
        const showAffectationModal = ref(false);
        const affectationModalMode = ref('assign');
        const sujetAffectLoading = ref(false);
        const mesStagiaires = ref([]);
        const stagiairesParProjet = reactive({});
        const sujetAffectForm = reactive({ projet_id: '', stagiaire_id: '', affectation_id: '' });
        const sujetAffectError = ref('');
        const sujetAffectSuccess = ref('');
        const departmentOptions = [
            'Télécommunication',
            'Cybersécurité',
            'Finance',
            'Marketing',
            'Vente',
            'RH',
            'IT',
            'Cloud',
            'Développement',
            'Business intelligence',
            'DATA'
        ];
        const fonctionOptions = [
            'Chef de projet',
            'Ingénieur',
            'Data Analyst',
            'Team Leader',
            'Consultant'
        ];
        const createUserForm = reactive({
            role: 'stagiaire',
            username: '',
            email: '',
            departement: '',
            fonction: '',
            type_stage: ''
        });
        const createUserError = ref('');
        const createUserSuccess = ref('');
        const encadrantRapportSearch = ref('');
        const encadrantProjetFilter = ref('all');
        const encadrantRapportFilter = ref('all');
        const encadrantSortMode = ref('priority');
        const chatbotStats = ref(null);
        const chatbotStatsLoading = ref(false);
        const showChatbotStats = ref(false);
        const activeSection = ref('dashboard');
        const isMobileSidebarOpen = ref(false);
        const toggleMobileSidebar = () => {
            isMobileSidebarOpen.value = !isMobileSidebarOpen.value;
        };
        const closeMobileSidebar = () => {
            isMobileSidebarOpen.value = false;
        };
        const searchAttestationQuery = ref('');
        const currentSectionTitle = computed(() => {
            const titles = {
                'dashboard': 'Tableau de bord',
                'attestations': user.role === 'RH' ? 'Gestion des attestations' : 'Demande d\'attestation',
                'affectations': 'Affectations stagiaires',
                'stagiaires': 'Annuaire des stagiaires',
                'encadrants': 'Annuaire des encadrants',
                'projets': 'Mes projets de stage',
                'rapports': 'Rapports de stage',
                'mon-projet': 'Mon projet de stage',
                'rapport': 'Mon rapport de stage',
                'dossier': 'Dossier numérique',
                'mon-profil': 'Mon profil',
                'chatbot': 'Assistant IA'
            };
            return titles[activeSection.value] || 'Espace de travail';
        });
        const nouveauMotDePasse = ref('');
        const confirmationMotDePasse = ref('');
        const passwordChangeError = ref('');
        const passwordChangeSuccess = ref('');
        const passwordChangeLoading = ref(false);
        const showPasswordChange = ref(false);
        const passwordChangeStep = ref('form'); // 'form' | 'verify' | 'success'
        const oldPassword = ref('');
        const verificationCode = ref('');
        const verificationId = ref(null);
       
        const resendCooldown = ref(0);

// ===== CAPTCHA SIMPLIFIÉ =====
const captcha = reactive({
    num1: 0,
    num2: 0,
    operator: '+',
    result: 0,
    userAnswer: '',
    error: '',
    success: false,
    attempts: 0
});

// Générer un nouveau captcha
const generateCaptcha = () => {
    captcha.num1 = Math.floor(Math.random() * 10) + 1;
    captcha.num2 = Math.floor(Math.random() * 10) + 1;
    const operators = ['+', '-', '×'];
    captcha.operator = operators[Math.floor(Math.random() * operators.length)];
    
    if (captcha.operator === '+') {
        captcha.result = captcha.num1 + captcha.num2;
    } else if (captcha.operator === '-') {
        if (captcha.num1 < captcha.num2) {
            [captcha.num1, captcha.num2] = [captcha.num2, captcha.num1];
        }
        captcha.result = captcha.num1 - captcha.num2;
    } else if (captcha.operator === '×') {
        captcha.result = captcha.num1 * captcha.num2;
    }
    
    captcha.userAnswer = '';
    captcha.error = '';
    captcha.success = false;
};

// Vérifier la réponse du captcha
const verifyCaptcha = () => {
    if (captcha.userAnswer === '' || captcha.userAnswer === null || captcha.userAnswer === undefined) {
        captcha.error = '';
        captcha.success = false;
        return false;
    }
    const userAnswer = parseInt(captcha.userAnswer);
    if (isNaN(userAnswer)) {
        captcha.error = 'Veuillez entrer un nombre valide.';
        captcha.success = false;
        return false;
    }
    
    if (userAnswer === captcha.result) {
        captcha.success = true;
        captcha.error = '';
        return true;
    } else {
        captcha.success = false;
        captcha.error = 'Réponse incorrecte. Veuillez réessayer.';
        captcha.attempts++;
        if (captcha.attempts >= 3) {
            generateCaptcha();
            captcha.attempts = 0;
        }
        return false;
    }
};

// Réinitialiser le captcha
const resetCaptcha = () => {
    generateCaptcha();
    captcha.attempts = 0;
    captcha.error = '';
    captcha.success = false;
};

// Générer le premier captcha au chargement
generateCaptcha();

        // ===== NOTIFICATIONS =====
        const showAppNotice = (type, text) => {
            appNotice.type = type;
            appNotice.text = String(text || '');
            if (appNoticeTimer) clearTimeout(appNoticeTimer);
            appNoticeTimer = setTimeout(() => {
                appNotice.type = '';
                appNotice.text = '';
                appNoticeTimer = null;
            }, 3500);
        };

        const clearAppNotice = () => {
            appNotice.type = '';
            appNotice.text = '';
            if (appNoticeTimer) {
                clearTimeout(appNoticeTimer);
                appNoticeTimer = null;
            }
        };

        // ===== FONCTIONS UTILISATEUR =====
        const assignUserState = (userData = {}) => {
            user.id = userData?.id ?? null;
            user.username = userData?.username || '';
            user.prenom = userData?.prenom || '';
            user.nom = userData?.nom || '';
            user.email = userData?.email || '';
            user.role = userData?.role || '';
            user.departement = String(userData?.departement || '').trim();
            user.fonction = userData?.fonction || '';
            user.type_stage = userData?.type_stage || '';  
            user.cin = userData?.cin || '';
            user.phone = userData?.phone || '';
            user.adresse = userData?.adresse || '';
            user.created_at = userData?.created_at || '';
        };


        const clearUserState = () => {
            assignUserState();
        };

        const resetRoleScopedState = () => {
            try { myRapport.value = null; } catch (e) { /* ignore */ }
            try { rapportView.value = null; } catch (e) { /* ignore */ }
            try { rapportFile.value = null; } catch (e) { /* ignore */ }
            try { rapportSubmitting.value = false; } catch (e) { /* ignore */ }
            try { remarqueSubmitting.value = false; } catch (e) { /* ignore */ }
            try { remarqueText.value = ''; } catch (e) { /* ignore */ }
            try { remarqueTextStagiaire.value = ''; } catch (e) { /* ignore */ }
            try { rapportTitreOption.value = 'Version 0'; } catch (e) { /* ignore */ }
            try { rapportError.value = ''; } catch (e) { /* ignore */ }
            try { rapportSuccess.value = ''; } catch (e) { /* ignore */ }
            try { monProjet.value = null; } catch (e) { /* ignore */ }
            try { attestationsStage.value = []; } catch (e) { /* ignore */ }
            try { mesStagiaires.value = []; } catch (e) { /* ignore */ }
            try { projets.value = []; } catch (e) { /* ignore */ }
            try { projetSaving.value = false; } catch (e) { /* ignore */ }
            try { projetDeleting.value = false; } catch (e) { /* ignore */ }
            try { sujetAffectLoading.value = false; } catch (e) { /* ignore */ }
            try { projetError.value = ''; } catch (e) { /* ignore */ }
            try { projetSuccess.value = ''; } catch (e) { /* ignore */ }
            try { sujetAffectError.value = ''; } catch (e) { /* ignore */ }
            try { sujetAffectSuccess.value = ''; } catch (e) { /* ignore */ }
            try { students.value = []; } catch (e) { /* ignore */ }
            try { encadrants.value = []; } catch (e) { /* ignore */ }
            try { affectations.value = []; } catch (e) { /* ignore */ }
            try { messages.value = []; } catch (e) { /* ignore */ }
            try { lastSuggestions.value = []; } catch (e) { /* ignore */ }
            try { lastAnswerMeta.value = null; } catch (e) { /* ignore */ }
            try { stagiairesDisponiblesList.value = []; } catch (e) { /* ignore */ }
            try { encadrantStagiaires.value = []; } catch (e) { /* ignore */ }
            try { encadrantStagiairesError.value = ''; } catch (e) { /* ignore */ }
            try { encadrantStagiairesSuccess.value = ''; } catch (e) { /* ignore */ }
            try { selectedStagiaireForEncadrant.value = ''; } catch (e) { /* ignore */ }
        };

                // ===== FETCH FONCTIONS =====
        const fetchAttestationsStage = async () => {
            try {
                const res = await axios.get('/api/attestations-stage');
                attestationsStage.value = res.data;
            } catch (e) {
                attestationsStage.value = [];
            }
        };
const fetchAffectations = async () => {
    try {
        console.log('🔄 fetchAffectations - Début');
        const res = await axios.get('/api/affectations');
        let affectationsData = Array.isArray(res.data) ? res.data : [];
        
        console.log('📥 Données brutes:', affectationsData.length);
        
        // ✅ ENRICHIR LES DONNÉES AVEC LES STAGIAIRES ET ENCADRANTS
        affectationsData = affectationsData.map(aff => {
            // Chercher le stagiaire dans la liste students
            const stagiaire = students.value.find(s => s.id === aff.stagiaire_id);
            // Chercher l'encadrant dans la liste encadrants
            const encadrant = encadrants.value.find(e => e.id === aff.encadrant_id);
            
            return {
                ...aff,
                // Remplacer les valeurs null par les données des objets trouvés
                stagiaire_prenom: aff.stagiaire_prenom || (stagiaire ? stagiaire.prenom : ''),
                stagiaire_nom: aff.stagiaire_nom || (stagiaire ? stagiaire.nom : ''),
                stagiaire_username: aff.stagiaire_username || (stagiaire ? stagiaire.username : ''),
                stagiaire_email: aff.stagiaire_email || (stagiaire ? stagiaire.email : ''),
                encadrant_prenom: aff.encadrant_prenom || (encadrant ? encadrant.prenom : ''),
                encadrant_nom: aff.encadrant_nom || (encadrant ? encadrant.nom : ''),
                encadrant_username: aff.encadrant_username || (encadrant ? encadrant.username : ''),
                encadrant_email: aff.encadrant_email || (encadrant ? encadrant.email : '')
            };
        });
        
        affectations.value = affectationsData;
        console.log('✅ affectations.value mis à jour:', affectations.value.length);
        console.log('📋 Premier élément enrichi:', affectations.value[0]);
        
    } catch (err) {
        console.error('❌ Erreur fetchAffectations:', err);
        affectations.value = [];
    }
};
const fetchStagiairesDisponibles = async () => {
    try {
        // ✅ Utiliser la liste des stagiaires déjà chargée
        const allStagiaires = students.value || [];
        const allAffectations = affectations.value || [];
        
        // IDs des stagiaires déjà affectés
        const affectedIds = new Set(allAffectations.map(a => a.stagiaire_id));
        
        // Filtrer les stagiaires non affectés
        const disponibles = allStagiaires.filter(s => !affectedIds.has(s.id));
        
        stagiairesDisponiblesList.value = disponibles;
        console.log('📋 Stagiaires disponibles:', stagiairesDisponiblesList.value.length);
        
    } catch (err) {
        console.error('❌ Erreur fetchStagiairesDisponibles:', err);
        stagiairesDisponiblesList.value = [];
    }
};
const refreshAffectationData = async () => {
    try {
        console.log('🔄 Rafraîchissement des données d\'affectation...');
        
        // 1. Recharger les utilisateurs
        await fetchUsers();
        console.log('✅ Users rechargés');
        
        // 2. Recharger les affectations
        await fetchAffectations();
        console.log('✅ Affectations rechargées');
        
        // 3. Mettre à jour la liste des stagiaires disponibles
        await fetchStagiairesDisponibles();
        console.log('✅ Stagiaires disponibles mis à jour');
        
        // 4. Réinitialiser le formulaire
        affectForm.stagiaire_id = '';
        affectForm.encadrant_id = '';
        affectError.value = '';
        affectSuccess.value = '';
        
        console.log('✅ Données rafraîchies');
    } catch (err) {
        console.error('❌ Erreur refreshAffectationData:', err);
    }
};


        const fetchUsers = async () => {
            if (user.role === 'RH') {
                try {
                    const response = await axios.get('/api/users');
                    students.value = response.data.students;
                    encadrants.value = response.data.encadrants;
                    await nextTick();
                } catch (err) {
                    console.error('Erreur fetchUsers:', err);
                }
            }
        };

        const fetchMonProjet = async () => {
            if (user.role !== 'stagiaire') return;
            projetLoading.value = true;
            try {
                const res = await axios.get('/api/affectation-projet-stagiaire');
                monProjet.value = res.data;
            } catch (err) {
                monProjet.value = null;
            } finally {
                projetLoading.value = false;
            }
        };

        const fetchProjets = async () => {
            if (user.role !== 'encadrant') return;
            try {
                const res = await axios.get('/api/projets');
                projets.value = res.data;
            } catch (err) {
                projets.value = [];
            }
        };

        const fetchMesStagiaires = async () => {
            if (user.role !== 'encadrant') return;
            try {
                const res = await axios.get('/api/mes-stagiaires');
                mesStagiaires.value = res.data;
                Object.keys(projetSelectionParStagiaire).forEach((k) => {
                    delete projetSelectionParStagiaire[k];
                });
                (mesStagiaires.value || []).forEach((s) => {
                    projetSelectionParStagiaire[s.id] = s.projet_id ? String(s.projet_id) : '';
                });
                Object.keys(rapportVersionsParStagiaire).forEach((k) => {
                    delete rapportVersionsParStagiaire[k];
                });
                await Promise.all(
                    (mesStagiaires.value || []).map(async (s) => {
                        try {
                            const rr = await axios.get(`/api/rapport-stage/${s.id}`);
                            rapportVersionsParStagiaire[s.id] = Array.isArray(rr.data?.versions)
                                ? rr.data.versions
                                : [];
                        } catch (e) {
                            rapportVersionsParStagiaire[s.id] = [];
                        }
                    })
                );
            } catch (err) {
                mesStagiaires.value = [];
                Object.keys(projetSelectionParStagiaire).forEach((k) => {
                    delete projetSelectionParStagiaire[k];
                });
                Object.keys(projetUpdateLoadingParStagiaire).forEach((k) => {
                    delete projetUpdateLoadingParStagiaire[k];
                });
                Object.keys(rapportVersionsParStagiaire).forEach((k) => {
                    delete rapportVersionsParStagiaire[k];
                });
            }
        };

        const fetchStagiairesParProjet = async (projetId) => {
            const key = String(projetId);
            try {
                const res = await axios.get(`/api/projets/${projetId}/stagiaires`);
                stagiairesParProjet[key] = res.data;
            } catch (err) {
                stagiairesParProjet[key] = [];
            }
        };

                // ===== FONCTIONS RAPPORTS =====
       const getRapportPdfPath = (stagiaireId, version) => {
            const versions = rapportVersionsParStagiaire[stagiaireId] || [];
            const hit = versions.find((v) => Number(v.version) === Number(version) && v.pdf_path);
            return hit ? hit.pdf_path : '';
        };

        const getRapportVersionStyle = (version) => {
            const v = Number(version);
            if (v === 0) return { color: '#2563eb' };
            if (v === 1) return { color: '#16a34a' };
            if (v === 2) return { color: '#f97316' };
            return {};
        };

        const formatRapportDate = (dateStr) => {
            if (!dateStr) return 'Date non renseignée';
            try {
                const d = new Date(dateStr);
                if (isNaN(d.getTime())) return dateStr;
                return d.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
            } catch (e) {
                return dateStr;
            }
        };

        const formatDate = (dateStr) => {
            if (!dateStr) return '-';
            try {
                const d = new Date(dateStr);
                if (isNaN(d.getTime())) return dateStr;
                return d.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric' });
            } catch (e) {
                return dateStr;
            }
        };

        const formatFileSize = (bytes) => {
            if (!bytes || isNaN(bytes)) return '';
            if (bytes < 1024) return bytes + ' octets';
            if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' Ko';
            return (bytes / (1024 * 1024)).toFixed(2) + ' Mo';
        };

        const clearRapportFile = () => {
            rapportFile.value = null;
            const inputEl = document.getElementById('rapport-file');
            if (inputEl) inputEl.value = '';
        };

        const getVersionLabel = (v) => {
            const num = Number(v);
            if (num === 0) return 'Version 0 — Initiale';
            if (num === 1) return 'Version 1 — Intermédiaire';
            if (num === 2) return 'Version 2 — Finale';
            return `Version ${v}`;
        };

        const getVersionBadgeClass = (v) => {
            const num = Number(v);
            if (num === 0) return 'rapport-badge--v0';
            if (num === 1) return 'rapport-badge--v1';
            if (num === 2) return 'rapport-badge--v2';
            return '';
        };


        const hasAnyRapportForStagiaire = (stagiaireId) => {
            const versions = rapportVersionsParStagiaire[stagiaireId] || [];
            return versions.length > 0;
        };

        const getLatestRapportVersion = (stagiaireId) => {
            const versions = rapportVersionsParStagiaire[stagiaireId] || [];
            if (!versions.length) return null;
            return versions.reduce((maxVersion, item) => {
                const currentVersion = Number(item?.version);
                return Number.isFinite(currentVersion) && currentVersion > maxVersion ? currentVersion : maxVersion;
            }, -1);
        };

const ouvrirRemarqueVersion = async (stagiaireId, version) => {
    // Ouvrir le rapport avec la version spécifique
    await viewRapport(stagiaireId, version);
    
    // Faire défiler jusqu'au champ de remarque
    setTimeout(() => {
        const textarea = document.querySelector('textarea[placeholder="Écrire un message pour cette version..."]');
        if (textarea) {
            textarea.scrollIntoView({ behavior: 'smooth', block: 'center' });
            textarea.focus();
        }
    }, 100);
};


        const getLatestRapportDate = (stagiaireId) => {
            const versions = rapportVersionsParStagiaire[stagiaireId] || [];
            if (!versions.length) return '';
            const latest = versions.reduce((latestItem, currentItem) => {
                const latestDate = latestItem?.date_depot ? new Date(latestItem.date_depot).getTime() : -1;
                const currentDate = currentItem?.date_depot ? new Date(currentItem.date_depot).getTime() : -1;
                return currentDate > latestDate ? currentItem : latestItem;
            }, null);
            return latest?.date_depot || '';
        };

        const getSelectedProjetForStagiaire = (stagiaire) => {
            if (!stagiaire) return null;
            const selectedId = String(projetSelectionParStagiaire[stagiaire.id] || '').trim();
            if (!selectedId) return null;
            return (projets.value || []).find((p) => String(p.id) === selectedId) || null;
        };

        const getEncadrantPriorityLevel = (stagiaire) => {
            const hasProjet = !!getSelectedProjetForStagiaire(stagiaire);
            const hasRapport = hasAnyRapportForStagiaire(stagiaire?.id);
            if (!hasProjet) return 'urgent';
            if (!hasRapport) return 'suivi';
            return 'ok';
        };

        const getEncadrantPriorityMeta = (stagiaire) => {
            const level = getEncadrantPriorityLevel(stagiaire);
            if (level === 'urgent') {
                return { label: 'Urgent', className: 'bg-danger' };
            }
            if (level === 'suivi') {
                return { label: 'A suivre', className: 'bg-warning text-dark' };
            }
            return { label: '', className: 'bg-success' };
        };

        const getEncadrantRowStyle = (stagiaire) => {
            const hasProjet = !!getSelectedProjetForStagiaire(stagiaire);
            const hasRapport = hasAnyRapportForStagiaire(stagiaire?.id);
            if (!hasProjet) {
                return {
                    backgroundColor: '#fff1f2',
                    borderLeft: '4px solid #dc2626'
                };
            }
            if (!hasRapport) {
                return {
                    backgroundColor: '#fff7ed',
                    borderLeft: '4px solid #f97316'
                };
            }
            return {};
        };

        const getProjetTitreById = (projetId) => {
            const hit = (projets.value || []).find((p) => String(p.id) === String(projetId || ''));
            return hit ? hit.titre : '-';
        };

        const getStagiairesAffectesPourProjet = (projetId) => {
            if (!projetId) return [];
            return (mesStagiaires.value || []).filter((s) => String(s.projet_id) === String(projetId));
        };

        const getProjetTypeBadgeClass = (type) => {
            const t = String(type || '').toLowerCase();
            if (t.includes('pfe')) return 'badge-esprit-red';
            if (t.includes('été') || t.includes('ete')) return 'badge-esprit-warning';
            if (t.includes('technicien')) return 'badge-esprit-info';
            return 'badge-esprit-neutral';
        };

        const getStagiairesForSelectedProjet = () => {
            const key = String(sujetAffectForm.projet_id || '');
            return (stagiairesParProjet[key] || []).map((item) => ({
                id: item.id,
                username: item.username,
                email: item.email,
                affectation_id: item.affectation_id || item.id
            }));
        };

        const fetchMyRapport = async (stagiaireId = null, version = null) => {
            rapportLoading.value = true;
            rapportError.value = '';
            try {
                const id = stagiaireId || user.id;
                const qs = (version !== null && version !== undefined) ? `?version=${encodeURIComponent(version)}` : '';
                const res = await axios.get(`/api/rapport-stage/${id}${qs}`);
                if (!stagiaireId) {
                    myRapport.value = res.data;
                    // Auto-advance selected version option to next unsubmitted version if current is submitted
                    const currentV = selectedRapportVersionNumber.value;
                    const submitted = new Set((res.data.versions || []).map(v => v.version));
                    if (currentV !== null && submitted.has(currentV)) {
                        for (const opt of versionOptions) {
                            if (!submitted.has(opt)) {
                                rapportTitreOption.value = 'Version ' + opt;
                                break;
                            }
                        }
                    }
                } else {
                    rapportView.value = res.data;
                }
            } catch (e) {
                if (!stagiaireId) myRapport.value = null;
                else rapportView.value = null;
                if (e.response?.status === 404) {
                    rapportError.value = '';
                } else {
                    rapportError.value = e.response?.data?.error || 'Impossible de charger le rapport.';
                }
            } finally {
                rapportLoading.value = false;
            }
        };

        const viewRapport = async (stagiaireId, version = null) => {
            await fetchMyRapport(stagiaireId, version);
        };

        const submitRapport = async () => {
            if (rapportSubmitting.value) return;
            rapportError.value = '';
            rapportSuccess.value = '';
            if (!rapportFile.value) {
                rapportError.value = 'Veuillez sélectionner un fichier PDF à déposer.';
                return;
            }
            if (!rapportFile.value.name || !rapportFile.value.name.toLowerCase().endsWith('.pdf')) {
                rapportError.value = 'Le document doit être un fichier au format PDF (.pdf).';
                return;
            }
            const selectedMatch = /\bVersion\s*(\d+)\b/i.exec(String(rapportTitreOption.value || ''));
            const selectedVersion = selectedMatch ? Number(selectedMatch[1]) : null;
            if (selectedVersion !== null && submittedVersions.value.has(selectedVersion)) {
                rapportError.value = `La version ${selectedVersion} a déjà été soumise et ne peut pas être modifiée.`;
                return;
            }
            if (allVersionsSubmitted.value) {
                rapportError.value = 'Toutes les versions autorisées (0, 1 et 2) ont déjà été soumises.';
                return;
            }
            const formData = new FormData();
            formData.append('pdf', rapportFile.value);
            if (rapportTitreOption.value) formData.append('titre', rapportTitreOption.value);
            
            rapportSubmitting.value = true;
            try {
                const res = await axios.post('/api/rapport-stage', formData, { 
                    headers: { 'Content-Type': 'multipart/form-data' } 
                });
                const versionDeposee = res.data?.version !== undefined ? res.data.version : selectedVersion;
                rapportSuccess.value = `Rapport (Version ${versionDeposee}) déposé avec succès !`;
                clearRapportFile();
                await fetchMyRapport();
            } catch (e) {
                rapportError.value = e.response?.data?.error || 'Erreur lors du dépôt du rapport.';
            } finally {
                rapportSubmitting.value = false;
            }
        };

        const addRemarque = async (stagiaireId, source = 'encadrant') => {
            const isStagiaire = source === 'stagiaire';
            const text = isStagiaire ? remarqueTextStagiaire.value : remarqueText.value;
            if (!String(text || '').trim()) return;
            if (remarqueSubmitting.value) return;
            const currentVersion = isStagiaire ? myRapport.value?.version : rapportView.value?.version;
            remarqueSubmitting.value = true;
            try {
                await axios.post(`/api/rapport-stage/${stagiaireId}/remarque`, {
                    contenu: text,
                    version: currentVersion
                });
                if (isStagiaire) remarqueTextStagiaire.value = '';
                else remarqueText.value = '';
                showAppNotice('success', 'Remarque envoyée avec succès.');
                if (isStagiaire) await fetchMyRapport(null, currentVersion);
                else await fetchMyRapport(stagiaireId, currentVersion);
            } catch (e) {
                showAppNotice('error', e.response?.data?.error || 'Erreur lors de l\'envoi de la remarque.');
            } finally {
                remarqueSubmitting.value = false;
            }
        };

        const ouvrirRemarqueRapide = async (stagiaireId) => {
            activeSection.value = 'rapports';
            await viewRapport(stagiaireId);
            setTimeout(() => {
                const textarea = document.querySelector('textarea[placeholder="Ajouter une remarque"]');
                if (textarea) {
                    textarea.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    textarea.focus();
                }
            }, 80);
        };

        const resetEncadrantRapportFilters = () => {
            encadrantRapportSearch.value = '';
            encadrantProjetFilter.value = 'all';
            encadrantRapportFilter.value = 'all';
            encadrantSortMode.value = 'priority';
        };

        // ===== FONCTIONS PROJETS =====
        const affecterStagiaireProjet = async (projetId, stagiaireId) => {
            try {
                await axios.post(`/api/projets/${projetId}/stagiaires`, { stagiaire_id: stagiaireId });
                await fetchStagiairesParProjet(projetId);
                await fetchMesStagiaires();
            } catch (err) {
                throw err;
            }
        };

        const desaffecterStagiaireProjet = async (projetId, affectationId) => {
            try {
                await axios.delete(`/api/projets/${projetId}/stagiaires/${affectationId}`);
                await fetchStagiairesParProjet(projetId);
                await fetchMesStagiaires();
            } catch (err) {
                throw err;
            }
        };

        const updateProjetStagiaire = async (stagiaire) => {
            if (!stagiaire || !stagiaire.id) return;
            const selectedProjetId = String(projetSelectionParStagiaire[stagiaire.id] || '').trim();
            if (!selectedProjetId) {
                rapportError.value = 'Veuillez sélectionner un projet.';
                return;
            }
            if (String(stagiaire.projet_id || '') === selectedProjetId) {
                rapportSuccess.value = 'Projet inchangé pour ce stagiaire.';
                return;
            }
            rapportError.value = '';
            rapportSuccess.value = '';
            projetUpdateLoadingParStagiaire[stagiaire.id] = true;
            try {
                if (stagiaire.affectation_projet_id && stagiaire.projet_id) {
                    await axios.delete(`/api/projets/${stagiaire.projet_id}/stagiaires/${stagiaire.affectation_projet_id}`);
                }
                await axios.post(`/api/projets/${selectedProjetId}/stagiaires`, {
                    stagiaire_id: stagiaire.id
                });
                await fetchMesStagiaires();
                rapportSuccess.value = 'Projet du stagiaire mis à jour avec succès.';
            } catch (err) {
                rapportError.value = err.response?.data?.error || 'Erreur lors de la mise à jour du projet du stagiaire.';
            } finally {
                projetUpdateLoadingParStagiaire[stagiaire.id] = false;
            }
        };

        const openProjetModal = (mode, projet = null) => {
            projetModalMode.value = mode;
            projetError.value = '';
            projetSuccess.value = '';
            if (mode === 'edit' && projet) {
                projetForm.id = projet.id;
                projetForm.type = projet.type;
                projetForm.titre = projet.titre;
                projetForm.objet = projet.objet;
                projetForm.outils = projet.outils;
            } else {
                projetForm.id = null;
                projetForm.type = '';
                projetForm.titre = '';
                projetForm.objet = '';
                projetForm.outils = '';
            }
            showProjetModal.value = true;
        };

        const closeProjetModal = () => {
            showProjetModal.value = false;
        };

        const openSelectedProjetModal = (stagiaire) => {
            const selectedProjet = getSelectedProjetForStagiaire(stagiaire);
            if (!selectedProjet) {
                rapportError.value = 'Selectionnez un projet pour afficher/modifier ses details.';
                return;
            }
            openProjetModal('edit', selectedProjet);
        };

        const openProjetPickerForStagiaire = (stagiaire) => {
            if (!stagiaire) return;
            projetPickerStagiaire.value = stagiaire;
            showProjetPickerModal.value = true;
        };

        const closeProjetPickerModal = () => {
            showProjetPickerModal.value = false;
            projetPickerStagiaire.value = null;
        };

        const chooseProjetForStagiaire = async (projetId) => {
            const stagiaire = projetPickerStagiaire.value;
            if (!stagiaire || !projetId) return;
            projetSelectionParStagiaire[stagiaire.id] = String(projetId);
            await updateProjetStagiaire(stagiaire);
            closeProjetPickerModal();
        };

        const handleProjetButtonClick = (stagiaire) => {
            const selectedProjet = getSelectedProjetForStagiaire(stagiaire);
            if (selectedProjet) {
                openProjetModal('edit', selectedProjet);
                return;
            }
            openProjetPickerForStagiaire(stagiaire);
        };

        const saveProjet = async () => {
            if (projetSaving.value) return;
            projetError.value = '';
            projetSuccess.value = '';
            if (!projetForm.type || !projetForm.titre || !projetForm.objet || !projetForm.outils) {
                projetError.value = 'Tous les champs marqués d\'un astérisque (*) sont obligatoires.';
                return;
            }
            projetSaving.value = true;
            try {
                if (projetModalMode.value === 'create') {
                    await axios.post('/api/projets', {
                        type: projetForm.type,
                        titre: projetForm.titre,
                        objet: projetForm.objet,
                        outils: projetForm.outils
                    });
                    showAppNotice('success', 'Projet créé avec succès.');
                } else {
                    await axios.put(`/api/projets/${projetForm.id}`, {
                        type: projetForm.type,
                        titre: projetForm.titre,
                        objet: projetForm.objet,
                        outils: projetForm.outils
                    });
                    showAppNotice('success', 'Projet mis à jour avec succès.');
                }
                await fetchProjets();
                await fetchMesStagiaires();
                closeProjetModal();
            } catch (err) {
                projetError.value = err.response?.data?.error || 'Erreur lors de l\'enregistrement du projet.';
            } finally {
                projetSaving.value = false;
            }
        };

        const deleteProjet = async (id) => {
            if (projetDeleting.value) return;
            const projet = (projets.value || []).find((item) => String(item.id) === String(id));
            const projetTitre = projet?.titre || 'ce projet';
            const affectes = getStagiairesAffectesPourProjet(id);
            let confirmMsg = `Confirmez-vous la suppression définitive du projet "${projetTitre}" ?`;
            if (affectes.length > 0) {
                confirmMsg = `Attention : Ce projet est actuellement attribué à ${affectes.length} stagiaire(s) (${affectes.map(s => s.username).join(', ')}).\n\nConfirmez-vous sa suppression définitive ?`;
            }
            if (!confirm(confirmMsg)) return;
            projetDeleting.value = true;
            try {
                await axios.delete(`/api/projets/${id}`);
                await fetchProjets();
                await fetchMesStagiaires();
                closeProjetModal();
                showAppNotice('success', 'Projet supprimé avec succès.');
            } catch (err) {
                const errMsg = err.response?.data?.error || 'Erreur lors de la suppression du projet';
                if (showProjetModal.value) {
                    projetError.value = errMsg;
                } else {
                    showAppNotice('error', errMsg);
                }
            } finally {
                projetDeleting.value = false;
            }
        };
        // ===== FONCTIONS ENCADRANT =====
        const loadEncadrantStagiaires = async (encadrantId) => {
            console.log('🔵 loadEncadrantStagiaires - DÉBUT pour encadrant:', encadrantId);
            encadrantStagiairesLoading.value = true;
            encadrantStagiairesError.value = '';
            try {
                const res = await axios.get(`/api/encadrant/${encadrantId}/stagiaires`);
                console.log('📥 Réponse reçue:', res.data);
                encadrantStagiaires.value = res.data.stagiaires || [];
                console.log('✅ Stagiaires chargés:', encadrantStagiaires.value.length);
            } catch (err) {
                console.error('❌ Erreur loadEncadrantStagiaires:', err);
                console.error('  Response:', err.response?.data);
                encadrantStagiairesError.value = err.response?.data?.error || 'Erreur lors du chargement';
                encadrantStagiaires.value = [];
            } finally {
                encadrantStagiairesLoading.value = false;
            }
            console.log('🔵 loadEncadrantStagiaires - FIN');
        };
const loadStagiairesDisponibles = async (encadrantId) => {
    console.log('🔵 loadStagiairesDisponibles - DÉBUT pour encadrant:', encadrantId);
    
    try {
        // 1. Récupérer TOUS les stagiaires
        const res = await axios.get('/api/users');
        const allStagiaires = res.data?.students || [];
        console.log('📋 Tous les stagiaires:', allStagiaires.length);
        
        if (!Array.isArray(allStagiaires) || allStagiaires.length === 0) {
            stagiairesDisponiblesList.value = [];
            return;
        }
        
        // 2. Récupérer TOUTES les affectations
        const affRes = await axios.get('/api/affectations');
        const allAffectations = Array.isArray(affRes.data) ? affRes.data : [];
        console.log('📋 Toutes les affectations:', allAffectations.length);
        
        // 3. IDs des stagiaires déjà affectés à CET encadrant
        const dejaAffectesIci = new Set(encadrantStagiaires.value.map(s => s.id));
        console.log('📋 Déjà affectés à cet encadrant:', Array.from(dejaAffectesIci));
        
        // ✅ 4. IDs des stagiaires déjà affectés ailleurs (à un autre encadrant)
        const dejaAffectesAilleurs = new Set();
        for (const a of allAffectations) {
            // Si le stagiaire est affecté et que ce n'est pas à l'encadrant actuel
            if (a.stagiaire_id && !dejaAffectesIci.has(a.stagiaire_id)) {
                dejaAffectesAilleurs.add(a.stagiaire_id);
            }
        }
        console.log('📋 Déjà affectés ailleurs:', Array.from(dejaAffectesAilleurs));
        
        // 5. Filtrer les stagiaires disponibles
        const disponibles = [];
        for (const s of allStagiaires) {
            const estDejaAffecteIci = dejaAffectesIci.has(s.id);
            const estDejaAffecteAilleurs = dejaAffectesAilleurs.has(s.id);
            
            // ✅ Un stagiaire est disponible s'il n'est affecté NI ici NI ailleurs
            if (!estDejaAffecteIci && !estDejaAffecteAilleurs) {
                disponibles.push(s);
            }
        }
        
        console.log('📋 Stagiaires disponibles:', disponibles.length);
        stagiairesDisponiblesList.value = [...disponibles];
        
        if (disponibles.length === 0 && allStagiaires.length > 0) {
            encadrantStagiairesError.value = 'Aucun stagiaire disponible (tous sont déjà affectés)';
        } else {
            encadrantStagiairesError.value = '';
        }
        
    } catch (err) {
        console.error('❌ Erreur loadStagiairesDisponibles:', err);
        stagiairesDisponiblesList.value = [];
        encadrantStagiairesError.value = err.response?.data?.error || 'Erreur lors du chargement des stagiaires disponibles';
    }
};
        // ✅ openEncadrantStagiairesModal - CORRIGÉE
   // ===== FONCTIONS ENCADRANT =====
const openEncadrantStagiairesModal = async (encadrant) => {
    console.log('🔵 openEncadrantStagiairesModal - DÉBUT pour encadrant:', encadrant?.id);
    
    // ✅ Réinitialiser les états
    encadrantStagiairesError.value = '';
    encadrantStagiairesSuccess.value = '';
    selectedStagiaireForEncadrant.value = '';
    encadrantStagiaires.value = [];
    stagiairesDisponiblesList.value = [];
    
    // ✅ Remplir les infos de l'encadrant
    editUser.id = encadrant.id;
    editUser.username = encadrant.username;
    editUser.email = encadrant.email;
    editUser.role = encadrant.role;
    editUser.departement = encadrant.departement || '';
    editUser.fonction = encadrant.fonction || '';
    editUser.password = '';
    editType.value = 'encadrant';
    
    // ✅ Ouvrir la modale AVANT de charger les données
    showEditModal.value = true;
    await nextTick();
    
    try {
        // ✅ Charger les stagiaires affectés à CET encadrant
        await loadEncadrantStagiaires(encadrant.id);
        console.log('✅ Stagiaires affectés chargés:', encadrantStagiaires.value.length);
        
        // ✅ Charger les stagiaires disponibles (non affectés)
        await loadStagiairesDisponibles(encadrant.id);
        console.log('✅ Stagiaires disponibles chargés:', stagiairesDisponiblesList.value.length);
        
    } catch (err) {
        console.error('❌ Erreur openEncadrantStagiairesModal:', err);
        encadrantStagiairesError.value = err.response?.data?.error || 'Erreur lors du chargement des données';
    }
    
    console.log('🔵 openEncadrantStagiairesModal - FIN');
};

      // ===== FONCTIONS ENCADRANT =====

const affecterStagiaireToEncadrant = async () => {
    console.log('🔵 affecterStagiaireToEncadrant - DÉBUT');
    console.log('  selectedStagiaireForEncadrant:', selectedStagiaireForEncadrant.value);
    console.log('  editUser.id:', editUser.id);
    
    // ✅ Vérification 1 : Stagiaire sélectionné
    if (!selectedStagiaireForEncadrant.value) {
        encadrantStagiairesError.value = 'Veuillez sélectionner un stagiaire';
        return;
    }
    
    // ✅ Vérification 2 : Limite de 5 stagiaires par encadrant
    if (encadrantStagiaires.value.length >= 5) {
        encadrantStagiairesError.value = 'Maximum 5 stagiaires atteint pour cet encadrant';
        return;
    }
    
    encadrantStagiairesLoading.value = true;
    encadrantStagiairesError.value = '';
    encadrantStagiairesSuccess.value = '';
    
    try {
        // ✅ Vérification 3 : Le stagiaire est-il déjà affecté à un encadrant ?
        const affectationsRes = await axios.get('/api/affectations');
        const allAffectations = affectationsRes.data || [];
        
        // Chercher si le stagiaire a déjà une affectation
        const affectationExistante = allAffectations.find(
            a => a.stagiaire_id === selectedStagiaireForEncadrant.value
        );
        
        if (affectationExistante) {
            // Si le stagiaire est déjà affecté, afficher un message d'erreur
            encadrantStagiairesError.value = `⚠️ Ce stagiaire est déjà affecté à l'encadrant "${affectationExistante.encadrant_username || 'inconnu'}"`;
            encadrantStagiairesLoading.value = false;
            return;
        }
        
        // ✅ Affecter le stagiaire à l'encadrant
        await axios.post('/api/affectations', {
            stagiaire_id: selectedStagiaireForEncadrant.value,
            encadrant_id: editUser.id
        });
        
        encadrantStagiairesSuccess.value = '✅ Stagiaire affecté avec succès !';
        selectedStagiaireForEncadrant.value = '';
        
        // ✅ Recharger les données
        await loadEncadrantStagiaires(editUser.id);
        await loadStagiairesDisponibles(editUser.id);
        await fetchUsers();
        await fetchAffectations();
        
        setTimeout(() => encadrantStagiairesSuccess.value = '', 3000);
        
    } catch (err) {
        console.error('❌ Erreur affectation:', err);
        
        // ✅ Gérer les erreurs de l'API
        if (err.response?.status === 400) {
            encadrantStagiairesError.value = '⚠️ Ce stagiaire est déjà affecté à un encadrant.';
        } else {
            encadrantStagiairesError.value = err.response?.data?.error || 'Erreur lors de l\'affectation';
        }
    } finally {
        encadrantStagiairesLoading.value = false;
    }
};

const desaffecterStagiaireFromEncadrant = async (stagiaireId) => {
    console.log('🔵 desaffecterStagiaireFromEncadrant - DÉBUT');
    console.log('  stagiaireId:', stagiaireId);
    console.log('  editUser.id:', editUser.id);
    
    if (!confirm('Voulez-vous vraiment désaffecter ce stagiaire ?')) return;
    
    encadrantStagiairesLoading.value = true;
    encadrantStagiairesError.value = '';
    encadrantStagiairesSuccess.value = '';
    
    try {
        // ✅ Récupérer l'affectation spécifique
        const affectationsRes = await axios.get('/api/affectations');
        const allAffectations = affectationsRes.data || [];
        
        // ✅ Trouver l'affectation pour ce stagiaire ET cet encadrant
        const affectation = allAffectations.find(a => 
            a.stagiaire_id === stagiaireId && 
            a.encadrant_id === editUser.id
        );
        
        if (!affectation) {
            encadrantStagiairesError.value = 'Affectation non trouvée';
            return;
        }
        
        console.log('✅ Affectation trouvée:', affectation.id);
        
        // ✅ Supprimer l'affectation
        await axios.delete(`/api/affectations/${affectation.id}`);
        encadrantStagiairesSuccess.value = 'Stagiaire désaffecté avec succès !';
        
        // ✅ Recharger les données
        await loadEncadrantStagiaires(editUser.id);
        await loadStagiairesDisponibles(editUser.id);
        await fetchUsers();
        await fetchAffectations();
        
        setTimeout(() => encadrantStagiairesSuccess.value = '', 3000);
        
        const errMsg = err.response?.data?.error || 'Erreur lors de la désaffectation';
        encadrantStagiairesError.value = errMsg;
        showAppNotice('error', errMsg);
    } finally {
        encadrantStagiairesLoading.value = false;
    }
};



                // ===== FONCTIONS AFFECTATIONS =====
    const affecterStagiaireEncadrant = async () => {
        if (affectLoading.value) return;
        affectError.value = '';
        affectSuccess.value = '';
        
        if (!affectForm.stagiaire_id || !affectForm.encadrant_id) {
            affectError.value = 'Veuillez sélectionner à la fois un stagiaire et un encadrant.';
            return;
        }
        
        // Vérifier la limite de 5 stagiaires par encadrant
        const encadrant = encadrants.value.find(e => String(e.id) === String(affectForm.encadrant_id));
        if (encadrant && (encadrant.stagiaires_count || 0) >= 5) {
            affectError.value = 'Cet encadrant a déjà atteint le quota maximal de 5 stagiaires.';
            return;
        }
        
        affectLoading.value = true;
        try {
            await axios.post('/api/affectations', {
                stagiaire_id: affectForm.stagiaire_id,
                encadrant_id: affectForm.encadrant_id
            });
            
            // Recharger les affectations et stagiaires disponibles
            await refreshAffectationData();
            
            affectSuccess.value = 'Le stagiaire a été affecté à l\'encadrant avec succès.';
            showAppNotice('success', 'Stagiaire affecté avec succès !');
            
        } catch (err) {
            console.error('Erreur affectation:', err);
            affectError.value = err.response?.data?.error || 'Erreur lors de l\'affectation du stagiaire.';
            showAppNotice('error', affectError.value);
        } finally {
            affectLoading.value = false;
        }
    };
const desaffecterStagiaireEncadrant = async (affectationId) => {
    if (!confirm('Désaffecter ce stagiaire ?')) return;
    
    try {
        await axios.delete(`/api/affectations/${affectationId}`);
        
        // ✅ Recharger toutes les données
        await fetchAffectations();
        await fetchUsers();
        await fetchStagiairesDisponibles();
        
        showAppNotice('success', '✅ Stagiaire désaffecté avec succès.');
    } catch (err) {
        showAppNotice('error', err.response?.data?.error || 'Erreur lors de la désaffectation');
    }
};

        // ===== FONCTIONS ATTESTATIONS =====
        const resetAttestationForm = () => {
            attestationForm.organisation = '';
            attestationForm.sujet = '';
            attestationForm.type_stage = '';
            attestationForm.date_debut = '';
            attestationForm.date_fin = '';
            attestationForm.cin = '';
            attestationForm.prenom = '';
            attestationForm.nom = '';
            attestationError.value = '';
        };

        const traiterAttestationStage = async (id, statut) => {
            attestationError.value = '';
            attestationSuccess.value = '';
            try {
                let payload = { statut };
                if (statut === 'refusée') {
                    if (!attestationRHComment.value || !attestationRHComment.value.trim()) {
                        attestationError.value = '⚠️ Un commentaire est obligatoire pour refuser une attestation.';
                        return;
                    }
                    payload.commentaire_rh = attestationRHComment.value.trim();
                } else {
                    payload.commentaire_rh = null;
                }
                await axios.put(`/api/attestation-stage/${id}`, payload);
                attestationSuccess.value = statut === 'refusée' ? 'Attestation refusée' : 'Attestation émise avec succès';
                attestationRHActionId.value = null;
                attestationRHComment.value = '';
                await fetchAttestationsStage();
            } catch (e) {
                attestationError.value = e.response?.data?.error || 'Erreur traitement';
            }
        };

        const envoyerAttestationStage = async () => {
    attestationError.value = '';
    attestationSuccess.value = '';
    
    // ✅ Validation des champs obligatoires
    if (!attestationForm.prenom || !attestationForm.prenom.trim()) {
        attestationError.value = '⚠️ Le prénom est obligatoire.';
        return;
    }
    if (!attestationForm.nom || !attestationForm.nom.trim()) {
        attestationError.value = '⚠️ Le nom est obligatoire.';
        return;
    }
    if (!attestationForm.organisation || !attestationForm.organisation.trim()) {
        attestationError.value = "⚠️ L'établissement d'accueil du stage est obligatoire.";
        return;
    }
    if (!attestationForm.sujet || !attestationForm.sujet.trim()) {
        attestationError.value = '⚠️ Le sujet du stage est obligatoire.';
        return;
    }
    if (attestationForm.sujet.trim().length < 3) {
        attestationError.value = '⚠️ Le sujet du stage doit contenir au moins 3 caractères.';
        return;
    }
    if (attestationForm.sujet.trim().length > 255) {
        attestationError.value = '⚠️ Le sujet du stage ne peut pas dépasser 255 caractères.';
        return;
    }
    if (!attestationForm.type_stage) {
        attestationError.value = '⚠️ Veuillez sélectionner un type de stage.';
        return;
    }
    if (!attestationForm.cin || attestationForm.cin.length !== 8) {
        attestationError.value = '⚠️ Le CIN doit contenir 8 chiffres exactement.';
        return;
    }
    if (!attestationForm.date_debut) {
        attestationError.value = '⚠️ La date de début est obligatoire.';
        return;
    }
    if (!attestationForm.date_fin) {
        attestationError.value = '⚠️ La date de fin est obligatoire.';
        return;
    }
    
    // ✅ Vérifier que la date de fin est après la date de début
    if (new Date(attestationForm.date_fin) <= new Date(attestationForm.date_debut)) {
        attestationError.value = '⚠️ La date de fin doit être après la date de début.';
        return;
    }
    
    try {
        const payload = {
            organisation: attestationForm.organisation.trim(),
            sujet: attestationForm.sujet.trim(),
            type_stage: attestationForm.type_stage,
            date_debut: attestationForm.date_debut,
            date_fin: attestationForm.date_fin,
            cin: attestationForm.cin.trim(),
            prenom: attestationForm.prenom.trim(),
            nom: attestationForm.nom.trim()
        };
        
        console.log('📤 Envoi de la demande d\'attestation:', payload);
        
        const response = await axios.post('/api/attestation-stage', payload);
        
        if (response.status === 201 || response.status === 200) {
            attestationSuccess.value = '✅ Votre demande d\'attestation a été soumise avec succès !';
            resetAttestationForm();
            await fetchAttestationsStage();
        }
        
    } catch (err) {
        console.error('❌ Erreur lors de la soumission:', err);
        console.error('  Réponse du serveur:', err.response?.data);
        
        if (err.response?.data?.error) {
            attestationError.value = '⚠️ ' + err.response.data.error;
        } else {
            attestationError.value = '⚠️ Erreur lors de la soumission. Veuillez réessayer.';
        }
    }
            
        };

        // ===== GESTION DES COMMENTAIRES RH =====
        const getCommentColor = (comment) => {
            if (!comment) return '#6c757d';
            const lower = comment.toLowerCase();
            if (lower.includes('urgent') || lower.includes('bloquant') || lower.includes('erreur')) {
                return '#dc3545';
            }
            if (lower.includes('attente') || lower.includes('vérifier') || lower.includes('revoir')) {
                return '#fd7e14';
            }
            return '#28a745';
        };

        const getCommentBg = (comment) => {
            if (!comment) return 'transparent';
            const lower = comment.toLowerCase();
            if (lower.includes('urgent') || lower.includes('bloquant') || lower.includes('erreur')) {
                return '#f8d7da';
            }
            if (lower.includes('attente') || lower.includes('vérifier') || lower.includes('revoir')) {
                return '#fff3cd';
            }
            return '#d4edda';
        };

        const showCommentModal = ref(false);
        const commentModalAttestation = ref(null);
        const commentModalText = ref('');

        const openCommentModal = (attestation) => {
            commentModalAttestation.value = attestation;
            commentModalText.value = attestation.commentaire_rh || '';
            showCommentModal.value = true;
        };

        const saveComment = async () => {
            if (!commentModalAttestation.value) return;
            try {
                await axios.put(`/api/attestation-stage/${commentModalAttestation.value.id}`, {
                    statut: commentModalAttestation.value.statut,
                    commentaire_rh: commentModalText.value.trim() || null
                });
                await fetchAttestationsStage();
                showCommentModal.value = false;
                showAppNotice('success', 'Commentaire mis à jour avec succès');
            } catch (err) {
                showAppNotice('error', err.response?.data?.error || 'Erreur lors de la mise à jour du commentaire');
            }
        };

        const isUrgent = (comment) => {
            if (!comment) return false;
            const lower = comment.toLowerCase();
            return lower.includes('urgent') || 
                   lower.includes('bloquant') || 
                   lower.includes('erreur') ||
                   lower.includes('critique');
        };

        const isWarning = (comment) => {
            if (!comment) return false;
            const lower = comment.toLowerCase();
            return lower.includes('attente') || 
                   lower.includes('vérifier') || 
                   lower.includes('revoir') ||
                   lower.includes('attention');
        };

        // ===== GESTION DES ATTESTATIONS (Modification) =====
        const showEditAttestationModal = ref(false);
        const editAttestationForm = reactive({
            id: null,
            organisation: '',
            sujet: '',
            type_stage: '',
            date_debut: '',
            date_fin: '',
            cin: '',
            nom: '',
            prenom: ''
        });

        const openEditAttestationModal = (attestation) => {
            editAttestationForm.id = attestation.id;
            editAttestationForm.organisation = attestation.organisation || '';
            editAttestationForm.sujet = attestation.sujet || '';
            editAttestationForm.type_stage = attestation.type_stage || '';
            editAttestationForm.date_debut = attestation.date_debut || '';
            editAttestationForm.date_fin = attestation.date_fin || '';
            editAttestationForm.cin = attestation.cin || '';
            editAttestationForm.nom = attestation.nom || '';
            editAttestationForm.prenom = attestation.prenom || '';
            showEditAttestationModal.value = true;
        };

        const updateAttestation = async () => {
            if (!editAttestationForm.id) return;
            try {
                const payload = {
                    statut: attestationsStage.value.find(a => a.id === editAttestationForm.id)?.statut || 'en attente',
                    organisation: editAttestationForm.organisation.trim(),
                    sujet: editAttestationForm.sujet ? editAttestationForm.sujet.trim() : '',
                    type_stage: editAttestationForm.type_stage.trim(),
                    date_debut: editAttestationForm.date_debut,
                    date_fin: editAttestationForm.date_fin,
                    cin: editAttestationForm.cin.trim(),
                    nom: editAttestationForm.nom,
                    prenom: editAttestationForm.prenom,
                };
                await axios.put(`/api/attestation-stage/${editAttestationForm.id}`, payload);
                await fetchAttestationsStage();
                showEditAttestationModal.value = false;
                showAppNotice('success', 'Attestation modifiée avec succès');
            } catch (err) {
                showAppNotice('error', err.response?.data?.error || 'Erreur lors de la modification');
            }
        };

        const telechargerAttestationPDF = (id) => {
            window.open(`/api/attestation-stage/${id}/pdf`, '_blank');
        };

        const supprimerAttestation = async (id) => {
            if (!confirm("Supprimer cette attestation ?")) return;
            try {
                await axios.delete(`/api/attestation-stage/${id}`);
                attestationSuccess.value = 'Attestation supprimée';
                await fetchAttestationsStage();
            } catch (e) {
                attestationError.value = e.response?.data?.error || 'Erreur suppression';
            }
        };

        // ===== HISTORIQUE AUDIT ATTESTATION =====
        const showAuditModal = ref(false);
        const auditTargetAttestation = ref(null);
        const auditEvents = ref([]);
        const auditLoading = ref(false);
        const auditError = ref('');

        const openAuditModal = async (attestation) => {
            auditTargetAttestation.value = attestation;
            showAuditModal.value = true;
            auditEvents.value = [];
            auditLoading.value = true;
            auditError.value = '';

            try {
                const response = await axios.get(`/api/attestation-stage/${attestation.id}/historique?order=desc`);
                auditEvents.value = Array.isArray(response.data) ? response.data : [];
            } catch (err) {
                console.error('Erreur chargement historique audit:', err);
                auditError.value = err.response?.data?.error || "Erreur lors du chargement de l'historique d'audit.";
            } finally {
                auditLoading.value = false;
            }
        };

        const closeAuditModal = () => {
            showAuditModal.value = false;
            auditTargetAttestation.value = null;
            auditEvents.value = [];
            auditError.value = '';
            auditLoading.value = false;
        };

        const formatAuditAction = (action) => {
            switch (action) {
                case 'CREATION': return 'Création de la demande';
                case 'MODIFICATION_RH': return 'Modification administrative';
                case 'CHANGEMENT_STATUT': return 'Changement de statut';
                case 'COMMENTAIRE_RH': return 'Commentaire RH';
                case 'SUPPRESSION_LOGIQUE': return 'Suppression de la demande';
                default: return action || 'Action';
            }
        };

        const getAuditActionBadgeClass = (action) => {
            switch (action) {
                case 'CREATION': return 'badge bg-primary';
                case 'MODIFICATION_RH': return 'badge bg-warning text-dark';
                case 'CHANGEMENT_STATUT': return 'badge bg-success';
                case 'COMMENTAIRE_RH': return 'badge bg-info text-dark';
                case 'SUPPRESSION_LOGIQUE': return 'badge bg-danger';
                default: return 'badge bg-secondary';
            }
        };

                // ===== COMPUTED =====
        const submittedVersions = computed(() => {
            const versions = myRapport.value?.versions || [];
            return new Set(versions.map(v => v.version));
        });

        const allVersionsSubmitted = computed(() => {
            return versionOptions.every(v => submittedVersions.value.has(v));
        });

        const nextAvailableVersion = computed(() => {
            for (const v of versionOptions) {
                if (!submittedVersions.value.has(v)) return v;
            }
            return null;
        });

        const selectedRapportVersionNumber = computed(() => {
            const m = /\bVersion\s*(\d+)\b/i.exec(String(rapportTitreOption.value || ''));
            return m ? Number(m[1]) : null;
        });

        const isSelectedVersionAlreadySubmitted = computed(() => {
            const v = selectedRapportVersionNumber.value;
            return v !== null && submittedVersions.value.has(v);
        });

        const activeVersionRemarques = computed(() => {
            if (!myRapport.value || !Array.isArray(myRapport.value.versions)) return [];
            const currentV = myRapport.value.version !== undefined && myRapport.value.version !== null 
                ? myRapport.value.version 
                : (myRapport.value.versions[myRapport.value.versions.length - 1]?.version);
            const versionObj = myRapport.value.versions.find(v => v.version === currentV);
            return versionObj?.remarques || [];
        });

        const attestationPreview = computed(() => {
            const nomComplet = [attestationForm?.prenom, attestationForm?.nom].filter(Boolean).join(' ') || user?.username || '[Nom et prénom du stagiaire]';
            const etablissement = attestationForm?.organisation?.trim() || '[Établissement d\'accueil]';
            const typeStage = attestationForm?.type_stage || '[Type de stage]';
            const sujet = attestationForm?.sujet?.trim() || '';
            const dateDebut = attestationForm?.date_debut || '[Date de début]';
            const dateFin = attestationForm?.date_fin || '[Date de fin]';
            const cin = attestationForm?.cin ? ` (CIN : ${attestationForm.cin})` : '';

            const firstChar = etablissement ? etablissement[0].toLowerCase() : '';
            const prep = 'aeiouyhéèê'.includes(firstChar) ? "d’" : "de ";
            const sujetClause = (sujet && sujet.toLowerCase() !== 'stage') ? ` portant sur le sujet : « ${sujet} »` : '';

            return [
                '====== ATTESTATION DE STAGE (Aperçu officiel ESPRIT) ======',
                '',
                'ECOLE SUPÉRIEURE PRIVÉE D\'INGÉNIERIE ET DE TECHNOLOGIES - ESPRIT',
                `Ariana, le ${new Date().toLocaleDateString('fr-FR')}`,
                '',
                'ATTESTATION DE STAGE',
                '',
                'Je soussigné Pr Tahar BEN Lakhdar Directeur fondateur de l’Ecole Supérieure Privée d’Ingénierie et de Technologies, Esprit ; atteste par la présente que :',
                '',
                `L’étudiant(e) : ${nomComplet}${cin}`,
                '',
                `a effectué son ${typeStage} au sein ${prep}${etablissement} durant la période allant du ${dateDebut} au ${dateFin}${sujetClause}.`,
                '',
                'Cette attestation est délivrée à l’intéressé(e) pour servir et valoir ce que de droit.',
                '',
                'P/Pr. Tahar BEN LAKHDAR',
                'Directeur Fondateur'
            ].join('\n');
        });

        const printAttestationPreview = () => {
            if (!attestationPreview) return;
            const w = window.open('', '_blank');
            const safe = attestationPreview
                .replace(/&/g,'&amp;')
                .replace(/</g,'&lt;')
                .replace(/>/g,'&gt;')
                .replace(/\n/g,'<br>');
            w.document.write(`<!DOCTYPE html><html><head><title>Aperçu Attestation</title><style>body{font-family:Arial,Helvetica,sans-serif;white-space:normal;font-size:13px;line-height:1.3;margin:24px;} h1{font-size:18px;margin-bottom:12px;} .bloc{border:1px solid #ccc;padding:16px;border-radius:8px;}</style></head><body><h1>Attestation de stage (Aperçu)</h1><div class="bloc">${safe}</div><script>window.print();</script></body></html>`);
            w.document.close();
        };

        const copyAttestationPreview = async () => {
            try {
                await navigator.clipboard.writeText(attestationPreview || '');
                attestationSuccess.value = 'Contenu copié dans le presse-papiers';
                setTimeout(()=> attestationSuccess.value='', 2500);
            } catch(e){
                attestationError.value = 'Impossible de copier';
            }
        };

        // ===== FONCTIONS AUTHENTIFICATION =====
        const forgotPassword = async () => {
            forgotSuccess.value = '';
            forgotError.value = '';
            if (!forgotEmail.value) {
                forgotError.value = 'Veuillez entrer votre email.';
                return;
            }
            try {
                loading.value = true;
                const res = await axios.post('/api/forgot-password', { email: forgotEmail.value });
                forgotSuccess.value = res.data?.message || 'Un email de réinitialisation a été envoyé.';
            } catch (err) {
                forgotError.value = err.response?.data?.error || 'Erreur lors de la demande.';
            } finally {
                loading.value = false;
            }
        };

        const checkAuth = async () => {
            try {
                const response = await axios.get('/api/user');
                if (response.data.authenticated) {
                    isAuthenticated.value = true;
                    assignUserState(response.data.user || {});
                    return true;
                } else {
                    isAuthenticated.value = false;
                    clearUserState();
                    return false;
                }
            } catch (err) {
                if (err.response?.status === 401) {
                    isAuthenticated.value = false;
                    clearUserState();
                    return false;
                }
                console.error('Erreur checkAuth:', err);
                isAuthenticated.value = false;
                clearUserState();
                return false;
            }
        };

        const refreshCurrentUserProfile = async ({ silent = false } = {}) => {
            try {
                const response = await axios.get('/api/user', {
                    withCredentials: true
                });
                if (response.data.authenticated) {
                    isAuthenticated.value = true;
                    assignUserState(response.data.user || {});
                    profileDebug.lastSyncAt = new Date().toLocaleString('fr-FR');
                    profileDebug.authChecked = true;
                    if (!silent && user.role === 'encadrant') {
                        showAppNotice('success', 'Profil encadrant actualise.');
                    }
                    return true;
                } else {
                    if (!silent) {
                        isAuthenticated.value = false;
                        resetRoleScopedState();
                        clearUserState();
                    }
                    profileDebug.authChecked = true;
                    return false;
                }
            } catch (err) {
                if (!silent) {
                    isAuthenticated.value = false;
                    resetRoleScopedState();
                    clearUserState();
                    console.log('Not authenticated');
                }
                profileDebug.authChecked = true;
                return false;
            }
        };

        const refreshEncadrantProfile = async () => {
            await refreshCurrentUserProfile();
        };

        const login = async () => {
            console.log('🔄 LOGIN: Début');
            console.log('  Username:', form.username);
            console.log('  Password:', form.password ? '********' : 'vide');
            if (!form.username || !form.password) {
                error.value = 'Veuillez remplir tous les champs';
                console.log('❌ Champs vides');
                return;
            }
            try {
                loading.value = true;
                error.value = '';
                success.value = '';
                console.log('📤 Envoi de la requête...');
                const response = await axios.post('/api/login', {
                    username: form.username,
                    password: form.password
                });
                console.log('📥 Réponse reçue:', response.data);
                if (response.data && response.data.user) {
                    console.log('✅ Connexion réussie!');
                    isAuthenticated.value = true;
                    user.id = response.data.user.id;
                    user.username = response.data.user.username;
                    user.email = response.data.user.email;
                    user.role = response.data.user.role;
                    user.departement = response.data.user.departement || '';
                    isLogin.value = false;
                    console.log('  user:', user.username);
                    console.log('  role:', user.role);
                    if (user.role === 'admin') {
                        window.location.href = '/admin';
                    } else {
                        window.location.reload();
                    }
                } else {
                    error.value = 'Réponse invalide du serveur';
                }
            } catch (err) {
                console.error('❌ Erreur:', err.response?.data || err.message);
                error.value = err.response?.data?.error || 'Login failed';
            } finally {
                loading.value = false;
            }
        };

        const register = async () => {
    if (!validateForm()) return;
    
    // ✅ VÉRIFICATION DU CAPTCHA
    if (!captcha.success) {
        error.value = 'Veuillez résoudre le captcha pour vous inscrire.';
        return;
    }
    
    try {
        loading.value = true;
        error.value = '';
        success.value = '';
        const response = await axios.post('/api/register', {
            username: form.username,
            prenom: form.prenom,
            nom: form.nom,
            email: form.email,
            password: form.password,
            role: form.role,
            type_stage: form.type_stage,
            cin: form.cin,
            phone: form.phone,
            adresse: form.adresse,
            departement: form.departement,
            fonction: form.fonction
        });
        success.value = 'Inscription réussie ! Vous pouvez maintenant vous connecter.';
        isLogin.value = true;
        form.email = '';
        form.password = '';
        form.username = '';
        form.nom = '';
        form.prenom = '';
        form.role = 'stagiaire';
        form.type_stage = '';
        form.cin = '';
        form.phone = '';
        form.adresse = '';
        form.departement = '';
        form.fonction = '';

        
        // ✅ RÉINITIALISER LE CAPTCHA APRÈS INSCRIPTION RÉUSSIE
        resetCaptcha();
        
        Object.keys(validationErrors).forEach(key => validationErrors[key] = '');
    } catch (err) {
        error.value = err.response?.data?.error || 'Registration failed';
    } finally {
        loading.value = false;
    }
};

        const logout = async () => {
            try {
                await axios.post('/api/logout');
                isAuthenticated.value = false;
                resetRoleScopedState();
                clearUserState();
                form.email = '';
                form.password = '';
                form.username = '';
                form.role = 'stagiaire';
                form.type_stage = '';
                Object.keys(validationErrors).forEach(key => validationErrors[key] = '');
            } catch (err) {
                error.value = 'Logout failed';
            }
        };


        // Dans app.js - remplacer changerMotDePasse
const changerMotDePasse = async () => {
    passwordChangeError.value = '';
    passwordChangeSuccess.value = '';
    
    if (nouveauMotDePasse.value === '000000') {
        passwordChangeError.value = 'Le mot de passe "000000" est trop faible. Veuillez choisir un mot de passe plus sécurisé.';
        return;
    }
    
    if (nouveauMotDePasse.value.length < 8) {
        passwordChangeError.value = 'Le mot de passe doit contenir au moins 8 caractères.';
        return;
    }
    
    if (nouveauMotDePasse.value !== confirmationMotDePasse.value) {
        passwordChangeError.value = 'Les mots de passe ne correspondent pas.';
        return;
    }
    
    passwordChangeLoading.value = true;
    
    try {
        // ✅ Utiliser la nouvelle route dédiée
        await axios.post('/api/change-password', {
            new_password: nouveauMotDePasse.value,
            confirm_password: confirmationMotDePasse.value
        });
        
        passwordChangeSuccess.value = 'Mot de passe changé avec succès !';
        nouveauMotDePasse.value = '';
        confirmationMotDePasse.value = '';
        
        showAppNotice('success', '🔐 Votre mot de passe a été changé avec succès !');
        
        setTimeout(() => {
            showPasswordChange.value = false;
        }, 2000);
        
        setTimeout(() => {
            if (confirm('Votre mot de passe a été changé. Voulez-vous vous reconnecter pour appliquer les changements ?')) {
                logout();
            }
        }, 3000);
        
    } catch (err) {
        console.error('Erreur changement mot de passe:', err);
        passwordChangeError.value = err.response?.data?.error || 'Erreur lors du changement de mot de passe.';
    } finally {
        passwordChangeLoading.value = false;
    }
};

// ===== NOUVELLES FONCTIONS POUR CHANGEMENT DE MOT DE PASSE AVEC VÉRIFICATION =====

const initPasswordChange = async () => {
    passwordChangeError.value = '';
    passwordChangeSuccess.value = '';
    
    // Vérifier l'ancien mot de passe
    if (!oldPassword.value) {
        passwordChangeError.value = 'Veuillez entrer votre mot de passe actuel.';
        return;
    }
    
    // Vérifier le nouveau mot de passe
    if (nouveauMotDePasse.value.length < 8) {
        passwordChangeError.value = 'Le nouveau mot de passe doit contenir au moins 8 caractères.';
        return;
    }
    
    if (nouveauMotDePasse.value !== confirmationMotDePasse.value) {
        passwordChangeError.value = 'Les mots de passe ne correspondent pas.';
        return;
    }
    
    if (nouveauMotDePasse.value === '000000' || nouveauMotDePasse.value === '123456' || nouveauMotDePasse.value === 'password') {
        passwordChangeError.value = 'Le mot de passe est trop faible. Veuillez en choisir un plus sécurisé.';
        return;
    }
    
    passwordChangeLoading.value = true;
    
    try {
        const response = await axios.post('/api/change-password/init', {
            old_password: oldPassword.value,
            new_password: nouveauMotDePasse.value,
            confirm_password: confirmationMotDePasse.value
        });
        
        verificationId.value = response.data.verification_id;
        passwordChangeStep.value = 'verify';
        passwordChangeSuccess.value = response.data.message || 'Code envoyé !';
        
        // Démarrer le compte à rebours pour le renvoi
        resendCooldown.value = 60;
        const timer = setInterval(() => {
            resendCooldown.value--;
            if (resendCooldown.value <= 0) {
                clearInterval(timer);
            }
        }, 1000);
        
        showAppNotice('success', '📧 Un code de vérification a été envoyé à votre email.');
        
    } catch (err) {
        passwordChangeError.value = err.response?.data?.error || 'Erreur lors de l\'initialisation.';
        showAppNotice('error', passwordChangeError.value);
    } finally {
        passwordChangeLoading.value = false;
    }
};

const verifyPasswordChange = async () => {
    passwordChangeError.value = '';
    passwordChangeSuccess.value = '';
    
    if (!verificationCode.value || verificationCode.value.length !== 6) {
        passwordChangeError.value = 'Veuillez entrer le code à 6 chiffres reçu par email.';
        return;
    }
    
    passwordChangeLoading.value = true;
    
    try {
        const response = await axios.post('/api/change-password/verify', {
            verification_id: verificationId.value,
            code: verificationCode.value,
            new_password: nouveauMotDePasse.value
        });
        
        // ✅ Succès - Email de confirmation envoyé par le backend
        if (response.data.message) {
            // Le backend a déjà envoyé l'email de confirmation
            console.log('✅ Email de confirmation envoyé avec succès');
        }
        
        passwordChangeStep.value = 'success';
        passwordChangeSuccess.value = '✅ Mot de passe changé avec succès ! Un email de confirmation vous a été envoyé.';
        showAppNotice('success', '🔐 Votre mot de passe a été changé avec succès !');
        
        // Réinitialiser les champs
        oldPassword.value = '';
        nouveauMotDePasse.value = '';
        confirmationMotDePasse.value = '';
        verificationCode.value = '';
        
        // Fermer automatiquement après 3 secondes
        setTimeout(() => {
            showPasswordChange.value = false;
            passwordChangeStep.value = 'form';
        }, 3000);
        
    } catch (err) {
        passwordChangeError.value = err.response?.data?.error || 'Code invalide ou expiré.';
        showAppNotice('error', passwordChangeError.value);
    } finally {
        passwordChangeLoading.value = false;
    }
};

const resendVerificationCode = async () => {
    if (resendCooldown.value > 0) {
        showAppNotice('info', `Veuillez attendre ${resendCooldown.value} secondes.`);
        return;
    }
    
    passwordChangeLoading.value = true;
    passwordChangeError.value = '';
    
    try {
        await axios.post('/api/change-password/resend', {
            verification_id: verificationId.value
        });
        
        passwordChangeSuccess.value = 'Nouveau code envoyé !';
        showAppNotice('success', '📧 Un nouveau code a été envoyé à votre email.');
        
        // Réinitialiser le compte à rebours
        resendCooldown.value = 60;
        const timer = setInterval(() => {
            resendCooldown.value--;
            if (resendCooldown.value <= 0) {
                clearInterval(timer);
            }
        }, 1000);
        
    } catch (err) {
        passwordChangeError.value = err.response?.data?.error || 'Erreur lors du renvoi.';
        showAppNotice('error', passwordChangeError.value);
    } finally {
        passwordChangeLoading.value = false;
    }
};

const cancelPasswordChange = () => {
    passwordChangeStep.value = 'form';
    oldPassword.value = '';
    nouveauMotDePasse.value = '';
    confirmationMotDePasse.value = '';
    verificationCode.value = '';
    verificationId.value = null;
    passwordChangeError.value = '';
    passwordChangeSuccess.value = '';
};

const openPasswordModal = () => {
    // Réinitialiser les états
    passwordChangeStep.value = 'form';
    oldPassword.value = '';
    nouveauMotDePasse.value = '';
    confirmationMotDePasse.value = '';
    verificationCode.value = '';
    verificationId.value = null;
    passwordChangeError.value = '';
    passwordChangeSuccess.value = '';
    showPasswordChange.value = true;
};




        // ===== FONCTIONS CRUD UTILISATEURS =====
      const createUserByRH = async () => {
    createUserError.value = '';
    createUserSuccess.value = '';

    // Mot de passe par défaut FIXE : 000000
    const DEFAULT_PASSWORD = '000000';

    console.log('createUserByRH - formulaire:', { ...createUserForm });

    const payload = {
        role: String(createUserForm.role || '').trim(),
        username: String(createUserForm.username || '').trim(),
        prenom: String(createUserForm.username || '').trim(),
        nom: '',
        email: String(createUserForm.email || '').trim().toLowerCase(),
        password: DEFAULT_PASSWORD,
        departement: String(createUserForm.departement || '').trim(),
        fonction: String(createUserForm.fonction || '').trim(),
        type_stage: String(createUserForm.type_stage || '').trim()
    };

    console.log('Payload envoyé:', payload);

    // Validations
    if (!payload.username) {
        createUserError.value = "Le nom d'utilisateur est requis.";
        return;
    }
    if (!payload.email) {
        createUserError.value = "L'email est requis.";
        return;
    }
    if (!payload.role) {
        createUserError.value = 'Le rôle est requis.';
        return;
    }

    if (payload.role === 'encadrant') {
        if (!payload.departement) {
            createUserError.value = 'Le département est requis pour un encadrant.';
            return;
        }
        if (!payload.fonction) {
            createUserError.value = 'La fonction est requise pour un encadrant.';
            return;
        }
    }

    if (payload.role === 'stagiaire') {
        if (!payload.type_stage) {
            createUserError.value = 'Le type de stage est requis pour un stagiaire.';
            return;
        }
    }

    try {
        const res = await axios.post('/api/users', payload);
        console.log('Réponse serveur:', res.data);
        
        // ✅ Message de succès avec le mot de passe par défaut
        createUserSuccess.value = 'Compte créé avec succès. Mot de passe par défaut : 000000';
        
        // Réinitialiser le formulaire
        createUserForm.role = 'stagiaire';
        createUserForm.username = '';
        createUserForm.email = '';
        createUserForm.departement = '';
        createUserForm.fonction = '';
        createUserForm.type_stage = '';
        
        await fetchUsers();
    } catch (err) {
        console.error('Erreur createUserByRH:', err);
        console.error('Réponse du serveur:', err.response?.data);
        
        const status = err?.response?.status;
        const apiError = err?.response?.data?.error;
        
        if (apiError) {
            createUserError.value = apiError;
        } else if (status === 400) {
            createUserError.value = 'Données invalides. Vérifiez tous les champs.';
        } else if (status === 401) {
            createUserError.value = 'Session expirée. Veuillez vous reconnecter.';
        } else if (typeof err?.response?.data === 'string' && err.response.data.trim()) {
            createUserError.value = err.response.data;
        } else {
            createUserError.value = 'Erreur lors de la création du compte.';
        }
    }
};        const openEditModal = async (userObj, type) => {
            if (type === 'encadrant') {
                await openEncadrantStagiairesModal(userObj);
                return;
            }
            editUser.id = userObj.id;
            editUser.username = userObj.username;
            editUser.email = userObj.email;
            editUser.role = userObj.role;
            editUser.departement = userObj.departement || '';
            editUser.type_stage = userObj.type_stage || '';
            editUser.password = '';
            editUser.fonction = userObj.fonction || '';
            editType.value = type;
            showEditModal.value = true;
        };

        const closeEditModal = () => {
            showEditModal.value = false;
            editUser.id = null;
            editUser.username = '';
            editUser.email = '';
            editUser.role = '';
            editUser.departement = '';
            editUser.type_stage = '';
            editUser.password = '';
            editUser.fonction = '';
            editType.value = '';
        };

        const updateUser = async () => {
            if (!editUser.id) return;
            if (editType.value === 'encadrant' && !String(editUser.departement || '').trim()) {
                showAppNotice('error', 'Le département est requis pour un encadrant');
                return;
            }
            try {
                const previousStudent = editType.value === 'stagiaire'
                    ? students.value.find(student => String(student.id) === String(editUser.id))
                    : null;
                const previousDepartment = String(previousStudent?.departement || '').trim();
                const nextDepartment = String(editUser.departement || '').trim();
                
                let payload = {};
                if (user.role === 'RH') {
                    // ✅ Le RH ne modifie QUE le département et le type de stage
                    payload = {
                        departement: nextDepartment
                    };
                    if (editType.value === 'stagiaire') {
                        payload.type_stage = editUser.type_stage || '';
                    }
                } else {
                    // ✅ L'Admin modifie tous les champs
                    payload = {
                        username: editUser.username,
                        email: editUser.email,
                        departement: nextDepartment
                    };
                    if (editType.value === 'stagiaire') {
                        payload.type_stage = editUser.type_stage || '';
                    }
                    if (editType.value === 'encadrant') {
                        payload.fonction = editUser.fonction || '';
                    }
                    if (editUser.password) payload.password = editUser.password;
                }

                await axios.put(`/api/users/${editUser.id}`, payload);
                await fetchUsers();
                closeEditModal();
                editUser.password = '';
                if (editType.value === 'stagiaire' && previousDepartment !== nextDepartment) {
                    showAppNotice('success', 'Le département du stagiaire a été modifié avec succès.');
                } else {
                    showAppNotice('success', 'Utilisateur modifié avec succès.');
                }
            } catch (err) {
                showAppNotice('error', err.response?.data?.error || 'Erreur lors de la modification');
            }
        };


        const askDeleteUser = (id) => {
            confirmDeleteId.value = id;
        };

        const cancelDelete = () => {
            confirmDeleteId.value = null;
        };

        const deleteUser = async (id) => {
            try {
                await axios.delete(`/api/users/${id}`);
                await fetchUsers();
                confirmDeleteId.value = null;
                showAppNotice('success', 'Utilisateur supprime avec succes.');
            } catch (err) {
                showAppNotice('error', err.response?.data?.error || 'Erreur lors de la suppression');
            }
        };

        const onRoleChange = () => {
            console.log('🔄 Rôle changé:', createUserForm.role);
            if (createUserForm.role === 'stagiaire') {
                createUserForm.fonction = '';
            } else if (createUserForm.role === 'encadrant') {
                createUserForm.type_stage = '';
            }
        };

        const resetFilters = () => {
            studentsSearch.value = '';
            studentsDepartementFilter.value = '';
            studentsTypeStageFilter.value = '';
        };

        const navigateTo = (sectionId) => {
            activeSection.value = sectionId;
            isMobileSidebarOpen.value = false;
            showEditModal.value = false;
            showCommentModal.value = false;
            if (sectionId === 'chatbot' || user.role === 'stagiaire') {
                showChatbotStats.value = false;
            }
            if (sectionId === 'attestations' || sectionId === 'dashboard') {
                fetchAttestationsStage();
            }
            nextTick(() => {
                const el = document.getElementById(sectionId);
                if (el) {
                    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
                } else {
                    window.scrollTo({ top: 0, behavior: 'smooth' });
                }
            });
        };


        // ===== FONCTIONS CHATBOT =====
        const formatMessageParagraphs = (rawText) => {
            if (!rawText) return [];
            const lines = String(rawText).split('\n');
            const blocks = [];
            let currentList = null;

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                if (!line) {
                    if (currentList && currentList.length) {
                        blocks.push({ isList: true, items: currentList });
                        currentList = null;
                    }
                    continue;
                }

                const bulletMatch = line.match(/^[-*•]\s+(.*)$/) || line.match(/^\d+[.)]\s+(.*)$/);
                if (bulletMatch) {
                    if (!currentList) currentList = [];
                    currentList.push(bulletMatch[1]);
                } else {
                    if (currentList && currentList.length) {
                        blocks.push({ isList: true, items: currentList });
                        currentList = null;
                    }
                    blocks.push({ isList: false, text: line });
                }
            }
            if (currentList && currentList.length) {
                blocks.push({ isList: true, items: currentList });
            }
            return blocks.length ? blocks : [{ isList: false, text: rawText }];
        };

        const uniqueSuggestions = (list) => {
            if (!Array.isArray(list)) return [];
            const seen = new Set();
            const result = [];
            for (let i = 0; i < list.length; i++) {
                const s = (list[i] || '').trim();
                if (s && !seen.has(s.toLowerCase())) {
                    seen.add(s.toLowerCase());
                    result.push(s);
                }
            }
            return result;
        };

        const handleEnterKey = (e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
                e.preventDefault();
                sendMessage();
            }
        };

        const handleSuggestionClick = (sugg) => {
            if (!sugg || loading.value) return;
            newMessage.value = sugg;
            sendMessage();
        };

        const clearChat = () => {
            messages.value = [];
            lastSuggestions.value = [];
            lastAnswerMeta.value = null;
            newMessage.value = '';
            showAutocomplete.value = false;
            autocompleteSuggestions.value = [];
            loadInitialSuggestions();
            setTimeout(() => {
                if (chatInputRef.value) chatInputRef.value.focus();
            }, 60);
        };

        const onChatInput = () => {
            if (autocompleteTimer) clearTimeout(autocompleteTimer);
            const query = newMessage.value.trim();
            if (query.length < 2) {
                autocompleteSuggestions.value = [];
                showAutocomplete.value = false;
                return;
            }
            autocompleteTimer = setTimeout(async () => {
                try {
                    const { data } = await axios.post('/api/chatbot/autocomplete', { question: query });
                    if (data.suggestions && data.suggestions.length) {
                        autocompleteSuggestions.value = data.suggestions;
                        showAutocomplete.value = true;
                    } else {
                        autocompleteSuggestions.value = [];
                        showAutocomplete.value = false;
                    }
                } catch (e) {
                    autocompleteSuggestions.value = [];
                    showAutocomplete.value = false;
                }
            }, 120);
        };

        const selectAutocomplete = (sugg) => {
            newMessage.value = sugg;
            autocompleteSuggestions.value = [];
            showAutocomplete.value = false;
            sendMessage();
        };

        const sendMessage = async () => {
            if (!newMessage.value.trim() || loading.value) return;
            const messageText = newMessage.value.trim();
            const userMsgId = Date.now();
            const nowTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
            messages.value.push({ 
                id: userMsgId, 
                type: 'user', 
                text: messageText, 
                time: nowTime 
            });
            newMessage.value = '';
            loading.value = true;
            showAutocomplete.value = false;
            autocompleteSuggestions.value = [];
            lastSuggestions.value = [];
            lastAnswerMeta.value = null;

            setTimeout(() => {
                const el = chatMessagesContainer.value || document.querySelector('.chatbot-body') || document.querySelector('.chat-messages');
                if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
            }, 40);

            try {
                const { data } = await axios.post('/api/ask', { question: messageText });
                const botId = Date.now() + 1;
                const botTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
                messages.value.push({ 
                    id: botId, 
                    type: 'bot', 
                    text: data.response, 
                    meta: data.meta, 
                    originQuestion: messageText,
                    time: botTime 
                });
                if (data.suggestions && data.suggestions.length) lastSuggestions.value = data.suggestions;
                if (data.meta) lastAnswerMeta.value = data.meta;
                setTimeout(() => {
                    const el = chatMessagesContainer.value || document.querySelector('.chatbot-body') || document.querySelector('.chat-messages');
                    if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
                }, 60);
            } catch (e) {
                const botId = Date.now() + 2;
                const botTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
                const errorMsg = e.response && e.response.data && e.response.data.error 
                    ? e.response.data.error 
                    : 'Désolé, une erreur technique est survenue lors du traitement de votre demande.';
                messages.value.push({ 
                    id: botId, 
                    type: 'bot', 
                    text: errorMsg,
                    isError: true,
                    time: botTime 
                });
            } finally {
                loading.value = false;
                setTimeout(() => {
                    if (chatInputRef.value) chatInputRef.value.focus();
                }, 50);
            }
        };

        const sendFeedback = async (messageObj, useful) => {
            if (!messageObj || messageObj.type !== 'bot' || feedbackState[messageObj.id]) return;
            try {
                await axios.post('/api/chatbot/feedback', {
                    question: messageObj.originQuestion || '',
                    answer: messageObj.text,
                    useful: !!useful,
                    meta: messageObj.meta || null
                });
                feedbackState[messageObj.id] = { sent: true, useful };
            } catch (e) {
                feedbackState[messageObj.id] = { sent: true, useful: null, error: true };
            }
        };

        const confidenceLabel = (sim) => {
            if (sim === undefined || sim === null) return '';
            if (sim >= 0.60) return 'Confiance: élevée';
            if (sim >= 0.40) return 'Confiance: moyenne';
            if (sim >= 0.25) return 'Confiance: faible';
            return 'Confiance: très faible';
        };

        const loadInitialSuggestions = async () => {
            try {
                const { data } = await axios.get('/api/chatbot/suggestions');
                initialSuggestions.value = data.suggestions || [];
            } catch (e) {
                initialSuggestions.value = [];
            }
        };

        const fetchChatbotStats = async () => {
            try {
                showChatbotStats.value = true;
                chatbotStatsLoading.value = true;
                const { data } = await axios.get('/api/chatbot/stats');
                chatbotStats.value = data;
            } catch(e){
                chatbotStats.value = { error: true };
            } finally {
                chatbotStatsLoading.value = false;
            }
        };

        const ouvrirAffectationDepuisProjet = async (projet) => {
            if (!projet || !projet.id) return;
            affectationModalMode.value = 'assign';
            sujetAffectForm.projet_id = String(projet.id);
            sujetAffectForm.stagiaire_id = '';
            sujetAffectForm.affectation_id = '';
            await fetchStagiairesParProjet(projet.id);
            const affectes = getStagiairesForSelectedProjet();
            if (affectes.length > 0) {
                sujetAffectForm.stagiaire_id = String(affectes[0].id || '');
            }
            showAffectationModal.value = true;
        };

        const ouvrirDesaffectationDepuisProjet = async (projet) => {
            if (!projet || !projet.id) return;
            affectationModalMode.value = 'unassign';
            sujetAffectForm.projet_id = String(projet.id);
            sujetAffectForm.stagiaire_id = '';
            sujetAffectForm.affectation_id = '';
            await fetchStagiairesParProjet(projet.id);
            const affectes = stagiairesParProjet[String(projet.id)] || [];
            if (affectes.length > 0) {
                sujetAffectForm.affectation_id = String(affectes[0].affectation_id || affectes[0].id || '');
                sujetAffectError.value = '';
            } else {
                sujetAffectError.value = 'Aucun stagiaire affecte a ce projet.';
            }
            showAffectationModal.value = true;
        };

        const closeAffectationModal = () => {
            showAffectationModal.value = false;
        };

        const enregistrerAffectationDepuisModal = async () => {
            if (sujetAffectLoading.value) return;
            sujetAffectError.value = '';
            sujetAffectSuccess.value = '';
            if (!sujetAffectForm.projet_id || !sujetAffectForm.stagiaire_id) {
                sujetAffectError.value = 'Veuillez sélectionner un stagiaire à affecter.';
                return;
            }
            sujetAffectLoading.value = true;
            try {
                await affecterStagiaireProjet(sujetAffectForm.projet_id, sujetAffectForm.stagiaire_id);
                showAppNotice('success', 'Sujet affecté au stagiaire avec succès.');
                closeAffectationModal();
                sujetAffectForm.stagiaire_id = '';
                await fetchMesStagiaires();
                await fetchProjets();
            } catch (err) {
                sujetAffectError.value = err.response?.data?.error || 'Erreur lors de l\'affectation du sujet.';
            } finally {
                sujetAffectLoading.value = false;
            }
        };

        const enregistrerDesaffectationDepuisModal = async () => {
            if (sujetAffectLoading.value) return;
            sujetAffectError.value = '';
            sujetAffectSuccess.value = '';
            if (!sujetAffectForm.projet_id || !sujetAffectForm.affectation_id) {
                sujetAffectError.value = 'Veuillez sélectionner un stagiaire à désaffecter.';
                return;
            }
            sujetAffectLoading.value = true;
            try {
                await desaffecterStagiaireProjet(sujetAffectForm.projet_id, sujetAffectForm.affectation_id);
                showAppNotice('success', 'Stagiaire désaffecté avec succès.');
                closeAffectationModal();
                sujetAffectForm.affectation_id = '';
                await fetchMesStagiaires();
                await fetchProjets();
            } catch (err) {
                sujetAffectError.value = err.response?.data?.error || 'Erreur lors de la désaffectation.';
            } finally {
                sujetAffectLoading.value = false;
            }
        };

        const affecterSujetStagiaire = async () => {
            sujetAffectError.value = '';
            sujetAffectSuccess.value = '';
            if (!sujetAffectForm.projet_id || !sujetAffectForm.stagiaire_id) {
                sujetAffectError.value = 'Sélectionner un projet et un stagiaire';
                return;
            }
            try {
                await affecterStagiaireProjet(sujetAffectForm.projet_id, sujetAffectForm.stagiaire_id);
                sujetAffectSuccess.value = 'Sujet affecté au stagiaire avec succès';
                sujetAffectForm.projet_id = '';
                sujetAffectForm.stagiaire_id = '';
                await fetchMesStagiaires();
                await fetchProjets();
            } catch (err) {
                sujetAffectError.value = err.response?.data?.error || 'Erreur lors de l\'affectation du sujet';
            }
        };

const openEditModalForUser = async (userId, type) => {
    console.log('🔵 openEditModalForUser - ID:', userId, 'Type:', type);
    
    try {
        // Récupérer l'utilisateur depuis la liste des stagiaires ou encadrants
        let user = null;
        
        if (type === 'stagiaire') {
            user = students.value.find(s => s.id === userId);
        } else if (type === 'encadrant') {
            user = encadrants.value.find(e => e.id === userId);
        }
        
        if (!user) {
            // Si l'utilisateur n'est pas trouvé, recharger les données
            await fetchUsers();
            if (type === 'stagiaire') {
                user = students.value.find(s => s.id === userId);
            } else if (type === 'encadrant') {
                user = encadrants.value.find(e => e.id === userId);
            }
        }
        
        if (user) {
            openEditModal(user, type);
        } else {
            showAppNotice('error', 'Utilisateur non trouvé');
        }
    } catch (err) {
        console.error('❌ Erreur openEditModalForUser:', err);
        showAppNotice('error', 'Erreur lors du chargement de l\'utilisateur');
    }
};

/**
 * Ouvre la modale de gestion des stagiaires pour un encadrant par son ID
 */
const openEncadrantStagiairesModalById = async (encadrantId) => {
    console.log('🔵 openEncadrantStagiairesModalById - ID:', encadrantId);
    
    try {
        // Récupérer l'encadrant depuis la liste
        let encadrant = encadrants.value.find(e => e.id === encadrantId);
        
        if (!encadrant) {
            // Si l'encadrant n'est pas trouvé, recharger les données
            await fetchUsers();
            encadrant = encadrants.value.find(e => e.id === encadrantId);
        }
        
        if (encadrant) {
            await openEncadrantStagiairesModal(encadrant);
        } else {
            showAppNotice('error', 'Encadrant non trouvé');
        }
    } catch (err) {
        console.error('❌ Erreur openEncadrantStagiairesModalById:', err);
        showAppNotice('error', 'Erreur lors du chargement de l\'encadrant');
    }
};





        const normalizeSearchText = (value) => String(value || '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLocaleLowerCase('fr-FR')
            .replace(/\s+/g, ' ')
            .trim();

        // ===== COMPUTED PROPERTIES =====
        const filteredAttestations = computed(() => {
            let list = attestationsStage.value || [];
            if (attestationFilter.value !== 'all') {
                list = list.filter(a => a.statut === attestationFilter.value);
            }
            const q = normalizeSearchText(searchAttestationQuery.value);
            if (q) {
                list = list.filter(a => {
                    const studentName = normalizeSearchText(`${a.stagiaire_prenom || ''} ${a.stagiaire_nom || ''} ${a.etudiant_nom || ''} ${a.stagiaire_username || ''} ${a.stagiaire_email || ''}`);
                    const org = normalizeSearchText(a.organisation || a.entreprise || a.etablissement_accueil || '');
                    const subject = normalizeSearchText(a.sujet || '');
                    const cin = normalizeSearchText(a.cin || '');
                    return studentName.includes(q) || org.includes(q) || subject.includes(q) || cin.includes(q);
                });
            }
            return list;
        });

        const matchesWordPrefix = (value, token) => String(value || '')
            .split(/[^a-z0-9]+/i)
            .filter(Boolean)
            .some((part) => part.startsWith(token));

        const matchesSearchTokensByPrefix = (fields, tokens) => {
            if (!tokens.length) return true;
            return tokens.every((token) =>
                fields.some((field) => matchesWordPrefix(normalizeSearchText(field), token))
            );
        };

        const departementOptionsForFilter = computed(() => {
            const depts = new Set();
            students.value.forEach(s => {
                if (s.departement) depts.add(s.departement);
            });
            return Array.from(depts).sort();
        });

        const typeStageOptionsForFilter = computed(() => {
            const types = new Set();
            students.value.forEach(s => {
                if (s.type_stage) types.add(s.type_stage);
            });
            const allTypes = ['Stage été', 'Stage technicien', 'PFE'];
            allTypes.forEach(t => types.add(t));
            return Array.from(types).sort();
        });

        const filteredStudents = computed(() => {
            const q = normalizeSearchText(studentsSearch.value);
            const searchTokens = q ? q.split(' ').filter(Boolean) : [];
            const deptFilter = studentsDepartementFilter.value;
            const typeFilter = studentsTypeStageFilter.value;
            return students.value.filter((s) => {
                if (deptFilter && deptFilter !== '' && s.departement !== deptFilter) {
                    return false;
                }
                if (typeFilter && typeFilter !== '' && s.type_stage !== typeFilter) {
                    return false;
                }
                if (searchTokens.length === 0) return true;
                return searchTokens.every((token) => {
                    if (token.length === 1) {
                        return matchesWordPrefix(s.username, token) ||
                               matchesWordPrefix(s.email, token) ||
                               matchesWordPrefix(s.departement || '', token) ||
                               matchesWordPrefix(s.fonction || '', token) ||
                               matchesWordPrefix(s.type_stage || '', token);
                    }
                    const searchFields = [
                        s.username,
                        s.email,
                        s.departement || '',
                        s.fonction || '',
                        s.type_stage || ''
                    ];
                    return searchFields.some(field => 
                        String(field).toLowerCase().includes(token)
                    );
                });
            });
        });

        const filteredEncadrants = computed(() => {
            const q = normalizeSearchText(encadrantsSearch.value);
            if (!q) return encadrants.value;
            const tokens = q.split(' ').filter(Boolean);
            return encadrants.value.filter((e) => {
                return tokens.every((token) => {
                    if (token.length === 1) {
                        return matchesWordPrefix(e.username, token) ||
                               matchesWordPrefix(e.email, token) ||
                               matchesWordPrefix(e.departement || '', token) ||
                               matchesWordPrefix(e.fonction || '', token) ||
                               matchesWordPrefix(String(e.stagiaires_count || 0), token);
                    }
                    const searchFields = [
                        e.username,
                        e.email,
                        e.departement || '',
                        e.fonction || '',
                        String(e.stagiaires_count || 0)
                    ];
                    return searchFields.some(field => 
                        String(field).toLowerCase().includes(token)
                    );
                });
            });
        });

   const filteredAffectations = computed(() => {
    let result = affectations.value || [];
    
    // Filtre par recherche textuelle
    const q = normalizeSearchText(affectationsSearch.value);
    if (q) {
        const tokens = q.split(' ').filter(Boolean);
        result = result.filter((aff) => {
            return matchesSearchTokensByPrefix([
                aff.stagiaire_username || '',
                aff.stagiaire_email || '',
                aff.encadrant_username || '',
                aff.encadrant_email || ''
            ], tokens);
        });
    }
    
    // Filtre par encadrant
    if (affectationsEncadrantFilter.value) {
        result = result.filter(aff => 
            String(aff.encadrant_id) === String(affectationsEncadrantFilter.value)
        );
    }
    
    return result;
});
        const stagiairesDisponiblesPourAffectation = computed(() => {
            const selectedProjetId = String(sujetAffectForm.projet_id || '').trim();
            return (mesStagiaires.value || []).filter((stagiaire) => {
                const projetId = String(stagiaire?.projet_id || '').trim();
                return !projetId || projetId === selectedProjetId;
            });
        });

        const filteredEncadrantRapports = computed(() => {
    const q = normalizeSearchText(encadrantRapportSearch.value);
    const searchTokens = q ? q.split(' ').filter(Boolean) : [];
    const typeFilter = encadrantTypeStageFilter.value;  // ✅ AJOUTÉ
    
    return (mesStagiaires.value || []).filter((s) => {
        const projet = getSelectedProjetForStagiaire(s);
        const hasProjet = !!projet;
        const hasRapport = hasAnyRapportForStagiaire(s.id);
        const username = normalizeSearchText(s.username);
        const email = normalizeSearchText(s.email);
        const projetTitre = normalizeSearchText(projet?.titre);
        const projetObjet = normalizeSearchText(projet?.objet);
        
        // ✅ FILTRE PAR TYPE DE STAGE
        if (typeFilter !== 'all' && s.type_stage !== typeFilter) {
            return false;
        }
        
        const matchesSearch = !searchTokens.length ||
            searchTokens.every((token) => {
                const emailLocalPart = String(s.email || '').split('@')[0];
                if (token.length === 1) {
                    return [username, emailLocalPart, projetTitre, projetObjet].some((value) => matchesWordPrefix(value, token));
                }
                return [username, s.email, projetTitre, projetObjet].some((value) => String(value || '').includes(token));
            });
        const matchesProjet = encadrantProjetFilter.value === 'all' ||
            (encadrantProjetFilter.value === 'with' && hasProjet) ||
            (encadrantProjetFilter.value === 'without' && !hasProjet);
        const matchesRapport = encadrantRapportFilter.value === 'all' ||
            (encadrantRapportFilter.value === 'has' && hasRapport) ||
            (encadrantRapportFilter.value === 'none' && !hasRapport);
        return matchesSearch && matchesProjet && matchesRapport;
    }).sort((left, right) => {
        // ✅ TRI PAR NOM UNIQUEMENT (le tri par priorité est supprimé)
        return String(left.username || '').localeCompare(String(right.username || ''), 'fr', { sensitivity: 'base' });
    });
});

        const countSansProjetEncadrant = computed(() =>
            (mesStagiaires.value || []).filter((s) => !getSelectedProjetForStagiaire(s)).length
        );
        const countSansRapportEncadrant = computed(() =>
            (mesStagiaires.value || []).filter((s) => !hasAnyRapportForStagiaire(s.id)).length
        );
        const countRapportsRecusEncadrant = computed(() =>
            (mesStagiaires.value || []).filter((s) => hasAnyRapportForStagiaire(s.id)).length
        );
        const countProjetsEncadrant = computed(() => (projets.value || []).length);
        const selectedEncadrantForAffectation = computed(() => {
            if (!affectForm.encadrant_id) return null;
            return (encadrants.value || []).find(e => String(e.id) === String(affectForm.encadrant_id)) || null;
        });
        const selectedStagiaireForAffectation = computed(() => {
            if (!affectForm.stagiaire_id) return null;
            return (stagiairesDisponiblesList.value || []).find(s => String(s.id) === String(affectForm.stagiaire_id)) || null;
        });

        const chatbotHitRate = computed(()=> {
            if(!chatbotStats.value || !chatbotStats.value.total_queries) return '0.0';
            return ((chatbotStats.value.hits / chatbotStats.value.total_queries)*100).toFixed(1);
        });
        const chatbotLowRate = computed(()=> {
            if(!chatbotStats.value || !chatbotStats.value.total_queries) return '0.0';
            return ((chatbotStats.value.low_confidence / chatbotStats.value.total_queries)*100).toFixed(1);
        });
        const isLoadingProjets = computed(()=> user.role==='encadrant' && projets.value.length===0 && projetLoading.value);
        const isLoadingAttestations = computed(()=> (user.role==='RH' || user.role==='stagiaire') && attestationsStage.value.length===0);

        // ===== WATCHERS =====
       // ===== WATCHERS =====
watch(
    () => [user.role, user.id],
    async ([role, id]) => {
        if (!role || !id) return;
        if (role === 'encadrant') {
            fetchProjets();
            fetchMesStagiaires();
        }
        if (role === 'RH') {
            console.log('🔄 Chargement des données RH...');
            
            // ✅ 1. D'abord charger les utilisateurs
            await fetchUsers();
            console.log('✅ Users chargés:', students.value.length, 'stagiaires,', encadrants.value.length, 'encadrants');
            
            // ✅ 2. Ensuite charger les affectations
            await fetchAffectations();
            console.log('✅ Affectations chargées:', affectations.value.length);
            
            // ✅ 3. Charger le reste
            fetchAttestationsStage();
            fetchStagiairesDisponibles();
            console.log('✅ Toutes les données RH sont chargées');
        }
        if (role === 'stagiaire') {
            fetchMonProjet();
            fetchAttestationsStage();
            fetchMyRapport();
        }
    }
);

        const handleWindowFocus = () => {
            if (isAuthenticated.value) {
                refreshCurrentUserProfile({ silent: true });
            }
        };

        // ===== FONCTION DE DÉBOGAGE =====
        const debugAffectations = async () => {
            console.log('🚨 ===== DEBUG AFFECTATIONS =====');
            
            try {
                const usersRes = await axios.get('/api/users');
                console.log('📋 Tous les stagiaires:', usersRes.data.students);
                console.log('📋 Tous les encadrants:', usersRes.data.encadrants);
                
                const affRes = await axios.get('/api/affectations');
                console.log('📋 Toutes les affectations:', affRes.data);
                
                const encadrants = usersRes.data.encadrants || [];
                for (const enc of encadrants) {
                    const stagiairesRes = await axios.get(`/api/encadrant/${enc.id}/stagiaires`);
                    console.log(`📋 Encadrant ${enc.username} (${enc.id}):`, stagiairesRes.data);
                }
                
                const affectedIds = new Set(affRes.data.map(a => a.stagiaire_id));
                const available = usersRes.data.students.filter(s => !affectedIds.has(s.id));
                console.log('📋 Stagiaires disponibles (non affectés):', available);
                
                console.log('📋 État de la modale:');
                console.log('  - showEncadrantStagiairesModal:', showEncadrantStagiairesModal.value);
                console.log('  - showEditModal:', showEditModal.value);
                console.log('  - editUser:', editUser);
                console.log('  - encadrantStagiaires.value:', encadrantStagiaires.value);
                console.log('  - stagiairesDisponiblesList.value:', stagiairesDisponiblesList.value);
                
            } catch (err) {
                console.error('❌ Erreur debugAffectations:', err);
            }
        };

        const lastFocusedTrigger = ref(null);

        const activeModalFlag = computed(() => {
            return Boolean(
                (typeof showAuditModal !== 'undefined' && showAuditModal.value) ||
                (typeof showEditAttestationModal !== 'undefined' && showEditAttestationModal.value) ||
                (typeof showCommentModal !== 'undefined' && showCommentModal.value) ||
                (typeof showPasswordChange !== 'undefined' && showPasswordChange.value) ||
                (typeof showChatbotStats !== 'undefined' && showChatbotStats.value) ||
                (typeof showEditModal !== 'undefined' && showEditModal.value) ||
                (typeof showProjetPickerModal !== 'undefined' && showProjetPickerModal.value) ||
                (typeof showAffectationModal !== 'undefined' && showAffectationModal.value) ||
                (typeof showProjetModal !== 'undefined' && showProjetModal.value)
            );
        });

        watch(activeModalFlag, (isOpen, wasOpen) => {
            if (isOpen && !wasOpen) {
                lastFocusedTrigger.value = document.activeElement;
                nextTick(() => {
                    const activeDialog = document.querySelector('.modal-overlay[role="dialog"]');
                    if (activeDialog) {
                        const firstInput = activeDialog.querySelector('input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not([disabled])');
                        if (firstInput && typeof firstInput.focus === 'function') {
                            firstInput.focus();
                        }
                    }
                });
            } else if (!isOpen && wasOpen) {
                if (lastFocusedTrigger.value && typeof lastFocusedTrigger.value.focus === 'function') {
                    lastFocusedTrigger.value.focus();
                    lastFocusedTrigger.value = null;
                }
            }
        });

        const handleKeyDown = (e) => {
            if (e.key === 'Escape') {
                if (typeof showAuditModal !== 'undefined' && showAuditModal.value) { closeAuditModal(); return; }
                if (typeof showEditAttestationModal !== 'undefined' && showEditAttestationModal.value) { showEditAttestationModal.value = false; return; }
                if (typeof showCommentModal !== 'undefined' && showCommentModal.value) { showCommentModal.value = false; return; }
                if (typeof showPasswordChange !== 'undefined' && showPasswordChange.value) { showPasswordChange.value = false; return; }
                if (typeof showChatbotStats !== 'undefined' && showChatbotStats.value) { showChatbotStats.value = false; return; }
                if (typeof showEditModal !== 'undefined' && showEditModal.value) { showEditModal.value = false; return; }
                if (typeof showProjetPickerModal !== 'undefined' && showProjetPickerModal.value) { showProjetPickerModal.value = false; return; }
                if (typeof showAffectationModal !== 'undefined' && showAffectationModal.value) { showAffectationModal.value = false; return; }
                if (typeof showProjetModal !== 'undefined' && showProjetModal.value) { showProjetModal.value = false; return; }
                if (isMobileSidebarOpen.value) { isMobileSidebarOpen.value = false; return; }
            } else if (e.key === 'Tab') {
                if (activeModalFlag.value) {
                    const activeDialog = document.querySelector('.modal-overlay[role="dialog"]');
                    if (activeDialog) {
                        const focusables = Array.from(activeDialog.querySelectorAll(
                            'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
                        )).filter(el => el.offsetParent !== null);
                        if (focusables.length > 0) {
                            const first = focusables[0];
                            const last = focusables[focusables.length - 1];
                            if (e.shiftKey) {
                                if (document.activeElement === first || !activeDialog.contains(document.activeElement)) {
                                    e.preventDefault();
                                    last.focus();
                                }
                            } else {
                                if (document.activeElement === last || !activeDialog.contains(document.activeElement)) {
                                    e.preventDefault();
                                    first.focus();
                                }
                            }
                        }
                    }
                }
            }
        };

        // ===== LIFE CYCLE =====
        onMounted(() => { 
            loadInitialSuggestions(); 
            checkAuth();
            if (typeof window !== 'undefined') {
                window.addEventListener('focus', handleWindowFocus);
                window.addEventListener('keydown', handleKeyDown);
                window.debugAffectations = debugAffectations;
            }
            currentUserRefreshInterval = setInterval(() => {
                if (isAuthenticated.value) {
                    refreshCurrentUserProfile({ silent: true });
                }
            }, 15000);
        });

        onBeforeUnmount(() => {
            if (typeof window !== 'undefined') {
                window.removeEventListener('focus', handleWindowFocus);
                window.removeEventListener('keydown', handleKeyDown);
            }
            if (currentUserRefreshInterval) {
                clearInterval(currentUserRefreshInterval);
                currentUserRefreshInterval = null;
            }
        });

        // ===== RETOUR =====
        return {
            // BRANDING
            currentYear,

            // THEME & SHELL
            theme,
            toggleTheme,
            applyTheme,
            isMobileSidebarOpen,
            toggleMobileSidebar,
            closeMobileSidebar,
            currentSectionTitle,
            searchAttestationQuery,
            
            // PDF
            pdfFile,
            pdfUploadStatus,
            dossierUploaded,
            stagiaireProgress,
            handlePdfChange,
            uploadPdf,
            
            // AUTH
            isAuthenticated,
            isLogin,
            showForgot,
            forgotEmail,
            forgotSuccess,
            forgotError,
            forgotPassword,
            loading,
            error,
            success,
            login,
            register,
            logout,
            checkAuth,
            
            // USER
            user,
            form,
            validationErrors,
            validateField,
            validateForm,
            profileDebug,
            
            // NOTIFICATIONS
            appNotice,
            clearAppNotice,
            
            // CHATBOT
            messages,
            newMessage,
            sendMessage,
            lastAnswerMeta,
            lastSuggestions,
            initialSuggestions,
            sendFeedback,
            autocompleteSuggestions,
            showAutocomplete,
            onChatInput,
            selectAutocomplete,
            feedbackState,
            loadInitialSuggestions,
            confidenceLabel,
            fetchChatbotStats,
            chatbotStats,
            chatbotStatsLoading,
            showChatbotStats,
            chatbotHitRate,
            chatbotLowRate,
            isInputFocused,
            chatMessagesContainer,
            chatInputRef,
            clearChat,
            handleSuggestionClick,
            handleEnterKey,
            formatMessageParagraphs,
            uniqueSuggestions,
            
            // STUDENTS & ENCADRANTS
            students,
            encadrants,
            studentsSearch,
            encadrantsSearch,
            studentsDepartementFilter,
            studentsTypeStageFilter,
            filteredStudents,
            filteredEncadrants,
            resetFilters,
            fetchUsers,
            departmentOptions,
            fonctionOptions,
            departementOptionsForFilter,
            typeStageOptionsForFilter,
            
            // CRUD
            createUserForm,
            createUserError,
            createUserSuccess,
            createUserByRH,
            onRoleChange,
            showEditModal,
            editUser,
            editType,
            openEditModal,
            closeEditModal,
            updateUser,
            confirmDeleteId,
            askDeleteUser,
            cancelDelete,
            deleteUser,
            
            // AFFECTATIONS (RH)
            affectations,
            affectForm,
            affectError,
            affectSuccess,
            affectLoading,
            selectedEncadrantForAffectation,
            selectedStagiaireForAffectation,
            affectationsSearch,
            fetchAffectations,
            filteredAffectations,
            affecterStagiaireEncadrant,
            desaffecterStagiaireEncadrant, 
            affecterStagiaireToEncadrant,
            desaffecterStagiaireFromEncadrant,
            openEditModalForUser,
            openEncadrantStagiairesModalById,
            stagiairesDisponibles,        
            fetchStagiairesDisponibles, 
             refreshAffectationData, 

            // ENCADRANT - GESTION STAGIAIRES
            encadrantStagiaires,
            encadrantStagiairesLoading,
            encadrantStagiairesError,
            encadrantStagiairesSuccess,
            stagiairesDisponiblesList,
            selectedStagiaireForEncadrant,
            showEncadrantStagiairesModal,
            openEncadrantStagiairesModal,
            loadEncadrantStagiaires,
            loadStagiairesDisponibles,
            affecterStagiaireToEncadrant,
            desaffecterStagiaireFromEncadrant,
            encadrantTypeStageFilter,
            
            // PROJETS
            projets,
            projetForm,
            showProjetModal,
            projetModalMode,
            projetError,
            projetSuccess,
            projetSaving,
            projetDeleting,
            openProjetModal,
            closeProjetModal,
            saveProjet,
            deleteProjet,
            fetchProjets,
            showProjetPickerModal,
            projetPickerStagiaire,
            openProjetPickerForStagiaire,
            closeProjetPickerModal,
            chooseProjetForStagiaire,
            handleProjetButtonClick,
            openSelectedProjetModal,
            getSelectedProjetForStagiaire,
            getProjetTitreById,
            getStagiairesAffectesPourProjet,
            getProjetTypeBadgeClass,
            
            // MES STAGIAIRES (Encadrant)
            mesStagiaires,
            fetchMesStagiaires,
            stagiairesParProjet,
            fetchStagiairesParProjet,
            stagiairesDisponiblesPourAffectation,
            getStagiairesForSelectedProjet,
            
            // AFFECTATIONS PROJET
            sujetAffectForm,
            sujetAffectError,
            sujetAffectSuccess,
            sujetAffectLoading,
            affecterSujetStagiaire,
            affecterStagiaireProjet,
            desaffecterStagiaireProjet,
            showAffectationModal,
            affectationModalMode,
            ouvrirAffectationDepuisProjet,
            ouvrirDesaffectationDepuisProjet,
            closeAffectationModal,
            enregistrerAffectationDepuisModal,
            enregistrerDesaffectationDepuisModal,
            encadrantsList,
            resetAffectationFilters,
            affectationsEncadrantFilter,
            
            // PROJET STAGIAIRE
            monProjet,
            projetLoading,
            fetchMonProjet,
            
            // RAPPORTS
            rapportFile,
            rapportTitreOption,
            versionOptions,
            submittedVersions,
            allVersionsSubmitted,
            nextAvailableVersion,
            selectedRapportVersionNumber,
            isSelectedVersionAlreadySubmitted,
            activeVersionRemarques,
            handleRapportFileChange,
            clearRapportFile,
            formatRapportDate,
            formatDate,
            formatFileSize,
            getVersionLabel,
            getVersionBadgeClass,
            myRapport,
            rapportLoading,
            rapportSubmitting,
            remarqueSubmitting,
            rapportError,
            rapportSuccess,
            rapportView,
            fetchMyRapport,
            submitRapport,
            viewRapport,
            remarqueText,
            remarqueTextStagiaire,
            addRemarque,
            ouvrirRemarqueRapide,
            
            // RAPPORTS ENCADRANT
            rapportVersionsParStagiaire,
            getRapportPdfPath,
            getRapportVersionStyle,
            hasAnyRapportForStagiaire,
            getLatestRapportVersion,
            getLatestRapportDate,
            getEncadrantPriorityMeta,
            getEncadrantRowStyle,
            resetEncadrantRapportFilters,
            encadrantRapportSearch,
            encadrantProjetFilter,
            encadrantRapportFilter,
            encadrantSortMode,
            filteredEncadrantRapports,
            countProjetsEncadrant,
            countRapportsRecusEncadrant,
            countSansProjetEncadrant,
            countSansRapportEncadrant,
            ouvrirRemarqueVersion,

             // ===== CAPTCHA (AJOUTER ICI) =====
            captcha,
            generateCaptcha,
            verifyCaptcha,
            resetCaptcha,
            
            // PROJET SELECTION
            projetSelectionParStagiaire,
            projetUpdateLoadingParStagiaire,
            updateProjetStagiaire,
            truncateText,
            
            // ATTESTATIONS
            attestationsStage,
            attestationForm,
            attestationError,
            attestationSuccess,
            attestationRHComment,
            attestationRHActionId,
            attestationFilter,
            filteredAttestations,
            envoyerAttestationStage,
            resetAttestationForm,
            fetchAttestationsStage,
            traiterAttestationStage,
            telechargerAttestationPDF,
            supprimerAttestation,
            attestationPreview,
            printAttestationPreview,
            copyAttestationPreview,
            isLoadingAttestations,
            
            // COMMENTAIRES RH
            getCommentColor,
            getCommentBg,
            showCommentModal,
            commentModalAttestation,
            commentModalText,
            openCommentModal,
            saveComment,
            isUrgent,
            isWarning,
            
            // EDITION ATTESTATION
            showEditAttestationModal,
            editAttestationForm,
            openEditAttestationModal,
            updateAttestation,
            
            // HISTORIQUE AUDIT ATTESTATION
            showAuditModal,
            auditTargetAttestation,
            auditEvents,
            auditLoading,
            auditError,
            openAuditModal,
            closeAuditModal,
            formatAuditAction,
            getAuditActionBadgeClass,
            
            // DEBUG
            debugAffectations,
            
            // NAVIGATION
            activeSection,
            navigateTo,
            
            // AUTRES
            isLoadingProjets,
            refreshEncadrantProfile,

            // Changement de mot de passe
            nouveauMotDePasse,
            confirmationMotDePasse,
            passwordChangeError,
            passwordChangeSuccess,
            passwordChangeLoading,
            showPasswordChange, 
            changerMotDePasse,
            openPasswordModal,
    
           // Force du mot de passe
            getPasswordStrength,
            getPasswordColor,
            getPasswordLabel,

    // Changement de mot de passe avec vérification (NOUVEAU)
    passwordChangeStep,         // ✅ AJOUTER
    oldPassword,                // ✅ AJOUTER
    verificationCode,           // ✅ AJOUTER
    verificationId,             // ✅ AJOUTER
    resendCooldown,             // ✅ AJOUTER
    initPasswordChange,         // ✅ AJOUTER
    verifyPasswordChange,       // ✅ AJOUTER
    resendVerificationCode,     // ✅ AJOUTER
    cancelPasswordChange,       // ✅ AJOUTER
    openPasswordModal, 
    // Force du mot de passe
    getPasswordStrength,
    getPasswordColor,
    getPasswordLabel,
         
        };
    }, // Fin de setup()
  
template: `
<!-- Authentication Screen -->
<div v-if="!isAuthenticated" class="auth-page">

    <!-- LEFT BRAND PANEL -->
    <div class="auth-left">
        <div class="auth-left-inner">
            <div class="auth-logo-wrap">
                <div class="auth-logo-icon">
                    <span>E</span>
                </div>
                <span class="auth-logo-word">ESPRIT</span>
            </div>
            <div class="auth-left-headline">
                Plateforme de Gestion<br>des Stages intelligente 
            </div>
        </div>
        <div class="auth-left-foot">
            <span>© {{ currentYear }} ESPRIT — Gestion des stages</span>
        </div>
    </div>

    <!-- RIGHT FORM PANEL -->
    <div class="auth-right">
        <div class="auth-theme-btn">
            <button @click="toggleTheme" :aria-label="theme==='dark' ? 'Passer au thème clair' : 'Passer au thème sombre'" class="btn btn-secondary btn-sm" style="display:flex;align-items:center;gap:6px;">
                <i v-if="theme==='dark'" class="fas fa-sun text-warning"></i>
                <i v-else class="fas fa-moon"></i>
                <span style="font-size:12px; font-weight:600;">{{ theme==='dark' ? 'Clair' : 'Sombre' }}</span>
            </button>
        </div>

        <div class="auth-form-wrap">
            <div class="auth-form-header">
                <div class="auth-form-icon">
                    <i v-if="showForgot" class="fa fa-lock"></i>
                    <i v-else-if="isLogin" class="fa fa-sign-in-alt"></i>
                    <i v-else class="fa fa-user-plus"></i>
                </div>
                <h2 class="auth-form-title" v-if="!showForgot">{{ isLogin ? 'Connexion' : 'Créer un compte' }}</h2>
                <h2 class="auth-form-title" v-else>Mot de passe oublié</h2>
                <p class="auth-form-sub" v-if="!showForgot && isLogin">Bienvenue, connectez-vous à votre espace</p>
                <p class="auth-form-sub" v-else-if="!showForgot && !isLogin">Renseignez vos informations pour vous inscrire</p>
                <p class="auth-form-sub" v-else>Entrez votre email pour réinitialiser votre mot de passe</p>
            </div>

            <!-- Forgot Password Form -->
            <div v-if="showForgot">
                <div v-if="forgotSuccess" class="success"><i class="fa fa-check-circle"></i> {{ forgotSuccess }}</div>
                <div v-if="forgotError" class="error"><i class="fa fa-exclamation-circle"></i> {{ forgotError }}</div>
                <div class="form-group">
                    <label for="forgot-email">Adresse email</label>
                    <div class="input-icon-wrap">
                        <i class="fa fa-envelope input-icon-left"></i>
                        <input id="forgot-email" type="email" v-model="forgotEmail" class="form-control input-with-icon" placeholder="votremail@esprit.tn" required>
                    </div>
                </div>
                <button type="button" @click="forgotPassword" :disabled="loading" class="btn btn-primary auth-submit-btn">
                    <i v-if="!loading" class="fa fa-paper-plane"></i>
                    <i v-else class="fa fa-spinner fa-spin"></i>
                    {{ loading ? 'Envoi en cours…' : 'Envoyer le lien de réinitialisation' }}
                </button>
                <p class="text-center mt-3">
                    <a href="#" @click.prevent="showForgot = false" style="color:var(--oo-red);font-weight:600;font-size:13px;">
                        <i class="fa fa-arrow-left" style="font-size:11px;"></i> Retour à la connexion
                    </a>
                </p>
            </div>
<!-- Login / Register Form -->
<div v-else>
    <div v-if="error" class="error"><i class="fa fa-exclamation-circle"></i> {{ error }}</div>
    <div v-if="success" class="success"><i class="fa fa-check-circle"></i> {{ success }}</div>

    <form @submit.prevent="isLogin ? login() : register()">
        <!-- ✅ Rôle (UNIQUEMENT EN MODE INSCRIPTION - STRICTEMENT STAGIAIRE) -->
        <div v-if="!isLogin" class="form-group">
            <label for="role">Rôle</label>
            <div class="input-icon-wrap">
                <i class="fa fa-id-badge input-icon-left"></i>
                <select id="role" v-model="form.role" class="form-control input-with-icon" disabled style="background-color: #f8f9fa; cursor: not-allowed;">
                    <option value="stagiaire">Stagiaire</option>
                </select>
            </div>
            <small class="text-muted" style="font-size: 11px; margin-top: 4px; display: block; color: #6c757d;">
                <i class="fa fa-info-circle"></i> L'auto-inscription est réservée aux stagiaires. Les comptes encadrants sont créés par l'administration.
            </small>
        </div>

        <!-- ✅ Type de stage (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin && form.role === 'stagiaire'" class="form-group">
            <label for="type-stage">Type de stage</label>
            <div class="input-icon-wrap">
                <i class="fa fa-briefcase input-icon-left"></i>
                <select id="type-stage" v-model="form.type_stage" class="form-control input-with-icon" required>
                    <option value="">Sélectionner un type de stage</option>
                    <option value="Stage été">Stage été</option>
                    <option value="Stage technicien">Stage technicien</option>
                    <option value="PFE">PFE</option>
                </select>
            </div>
        </div>

        <!-- ✅ PRÉNOM (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group">
            <label for="prenom">Prénom</label>
            <div class="input-icon-wrap">
                <i class="fa fa-user input-icon-left"></i>
                <input id="prenom" type="text" v-model="form.prenom"
                    @input="validateField('prenom', form.prenom)"
                    :class="['form-control', 'input-with-icon', { 'is-invalid': validationErrors.prenom }]"
                    placeholder="ex: Ahmed" required>
            </div>
            <div v-if="validationErrors.prenom" class="invalid-feedback">{{ validationErrors.prenom }}</div>
        </div>

        <!-- ✅ NOM (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group">
            <label for="nom">Nom</label>
            <div class="input-icon-wrap">
                <i class="fa fa-user input-icon-left"></i>
                <input id="nom" type="text" v-model="form.nom"
                    @input="validateField('nom', form.nom)"
                    :class="['form-control', 'input-with-icon', { 'is-invalid': validationErrors.nom }]"
                    placeholder="ex: Ben Ali" required>
            </div>
            <div v-if="validationErrors.nom" class="invalid-feedback">{{ validationErrors.nom }}</div>
        </div>

        <!-- ✅ NOM D'UTILISATEUR (TOUJOURS VISIBLE - CONNEXION ET INSCRIPTION) -->
        <div class="form-group">
            <label for="username">Nom d'utilisateur</label>
            <div class="input-icon-wrap">
                <i class="fa fa-user input-icon-left"></i>
                <input id="username" type="text" v-model="form.username"
                    @input="validateField('username', form.username)"
                    :class="['form-control', 'input-with-icon', { 'is-invalid': validationErrors.username }]"
                    placeholder="ex: ahmed.benali" required>
            </div>
            <div v-if="validationErrors.username" class="invalid-feedback">{{ validationErrors.username }}</div>
        </div>

        <!-- ✅ EMAIL (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group">
            <label for="email">Email</label>
            <div class="input-icon-wrap">
                <i class="fa fa-envelope input-icon-left"></i>
                <input id="email" type="email" v-model="form.email"
                    @input="validateField('email', form.email)"
                    :class="['form-control', 'input-with-icon', { 'is-invalid': validationErrors.email }]"
                    placeholder="ex: ahmed.benali@esprit.tn" required>
            </div>
            <div v-if="validationErrors.email" class="invalid-feedback">{{ validationErrors.email }}</div>
        </div>

        <!-- ✅ CIN (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group">
            <label for="cin">Numéro CIN</label>
            <div class="input-icon-wrap">
                <i class="fa fa-id-card input-icon-left"></i>
                <input id="cin" type="text" v-model="form.cin"
                    class="form-control input-with-icon"
                    placeholder="ex: 07123456" maxlength="10">
            </div>
        </div>

        <!-- ✅ TÉLÉPHONE (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group">
            <label for="phone">Numéro de Téléphone</label>
            <div class="input-icon-wrap">
                <i class="fa fa-phone input-icon-left"></i>
                <input id="phone" type="text" v-model="form.phone"
                    class="form-control input-with-icon"
                    placeholder="ex: +216 98 123 456">
            </div>
        </div>

        <!-- ✅ ADRESSE (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group">
            <label for="adresse">Adresse Domicile</label>
            <div class="input-icon-wrap">
                <i class="fa fa-map-marker-alt input-icon-left"></i>
                <input id="adresse" type="text" v-model="form.adresse"
                    class="form-control input-with-icon"
                    placeholder="ex: Rue du Lac, Tunis">
            </div>
        </div>

        <!-- ✅ DÉPARTEMENT (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group">
            <label for="departement">Département</label>
            <div class="input-icon-wrap">
                <i class="fa fa-building input-icon-left"></i>
                <select id="departement" v-model="form.departement" class="form-control input-with-icon">
                    <option value="">Sélectionner un département</option>
                    <option value="Télécommunication">Télécommunication</option>
                    <option value="Cybersécurité">Cybersécurité</option>
                    <option value="Finance">Finance</option>
                    <option value="Marketing">Marketing</option>
                    <option value="Vente">Vente</option>
                    <option value="RH">RH</option>
                    <option value="IT">IT</option>
                    <option value="Cloud">Cloud</option>
                    <option value="Développement">Développement</option>
                    <option value="Business intelligence">Business intelligence</option>
                    <option value="DATA">DATA</option>
                </select>
            </div>
        </div>

        <!-- ✅ FONCTION (UNIQUEMENT EN MODE INSCRIPTION POUR NON-STAGIAIRES) -->
        <div v-if="!isLogin && form.role !== 'stagiaire'" class="form-group">
            <label for="fonction">Fonction</label>
            <div class="input-icon-wrap">
                <i class="fa fa-user-cog input-icon-left"></i>
                <select id="fonction" v-model="form.fonction" class="form-control input-with-icon">
                    <option value="">Sélectionner une fonction</option>
                    <option value="Ingénieur">Ingénieur</option>
                    <option value="Technicien">Technicien</option>
                    <option value="Chef de projet">Chef de projet</option>
                    <option value="Consultant">Consultant</option>
                    <option value="Chef département">Chef département</option>
                    <option value="Manager">Manager</option>
                    <option value="Développeur">Développeur</option>
                    <option value="Analyste">Analyste</option>
                    <option value="Architecte">Architecte</option>
                    <option value="Responsable">Responsable</option>
                </select>
            </div>
        </div>


        <!-- ✅ MOT DE PASSE (TOUJOURS VISIBLE) -->
        <div class="form-group">
            <label for="password">Mot de passe</label>
            <div class="input-icon-wrap">
                <i class="fa fa-lock input-icon-left"></i>
                <input id="password" type="password" v-model="form.password"
                    @input="validateField('password', form.password)"
                    :class="['form-control', 'input-with-icon', { 'is-invalid': validationErrors.password }]"
                    placeholder="********" required>
            </div>
            <div v-if="validationErrors.password" class="invalid-feedback">{{ validationErrors.password }}</div>
        </div>

        <!-- ✅ CAPTCHA (UNIQUEMENT EN MODE INSCRIPTION) -->
        <div v-if="!isLogin" class="form-group captcha-box" style="margin: 15px 0; padding: 12px; background: #f8f9fa; border: 1px solid #e2e8f0; border-radius: 8px;">
            <label style="font-weight: 600; font-size: 13px; color: #2d3748; display: block; margin-bottom: 8px;">
                <i class="fa fa-shield-alt" style="color: var(--oo-red, #ed1c24); margin-right: 5px;"></i>
                Vérification anti-robot (Captcha)
            </label>
            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                <div style="font-weight: 700; font-size: 16px; background: #fff; padding: 6px 14px; border-radius: 6px; border: 1px solid #cbd5e0; letter-spacing: 1px; color: #1a202c; min-width: 110px; text-align: center;">
                    {{ captcha.num1 }} {{ captcha.operator }} {{ captcha.num2 }} = ?
                </div>
                <button type="button" @click="resetCaptcha" class="btn btn-sm btn-outline-secondary" title="Nouvelle question" style="padding: 6px 10px; height: 36px;">
                    <i class="fa fa-sync-alt"></i>
                </button>
            </div>
            <div style="margin-top: 10px; display: flex; gap: 10px; align-items: center;">
                <input type="number" v-model="captcha.userAnswer" @input="verifyCaptcha" class="form-control" placeholder="Réponse" style="max-width: 120px; font-weight: 600;" :disabled="captcha.success">
                <span v-if="captcha.success" class="badge" style="background-color: #28a745; color: #fff; padding: 6px 10px; border-radius: 4px; font-size: 12px; font-weight: 600;">
                    <i class="fa fa-check-circle"></i> Captcha Valide
                </span>
            </div>
            <div v-if="captcha.error" style="font-size: 12px; color: #e53e3e; margin-top: 5px; font-weight: 500;">
                {{ captcha.error }}
            </div>
        </div>

        <button type="submit" :disabled="loading" class="btn btn-primary auth-submit-btn">
            <i v-if="!loading && isLogin" class="fa fa-sign-in-alt"></i>
            <i v-if="!loading && !isLogin" class="fa fa-user-plus"></i>
            <i v-if="loading" class="fa fa-spinner fa-spin"></i>
            {{ loading ? 'Traitement…' : (isLogin ? 'Se connecter' : "S'inscrire") }}
        </button>
    </form>

    <div v-if="isLogin" class="auth-forgot-link" style="text-align:center; margin-top:12px;">
        <a href="#" @click.prevent="showForgot = true" style="color:var(--oo-red); font-size:13px; text-decoration:none;">
            <i class="fa fa-lock" style="font-size:11px;"></i> Mot de passe oublié ?
        </a>
    </div>
    <div class="auth-switch">
        <span>{{ isLogin ? 'Pas encore de compte ?' : 'Déjà inscrit ?' }}</span>
        <a href="#" @click.prevent="isLogin = !isLogin; error = ''; success = ''; Object.keys(validationErrors).forEach(key => validationErrors[key] = '')">
            {{ isLogin ? 'Créer un compte' : 'Se connecter' }}

                    </a>
                </div>
            </div>
        </div>
    </div>
</div>

    <!-- Main Application Layout -->
    <div v-else class="main-layout">
        <!-- Backdrop for mobile drawer navigation -->
        <div class="sidebar-backdrop" :class="{ 'is-open': isMobileSidebarOpen }" @click="closeMobileSidebar"></div>

        <!-- ═══ SIDEBAR ═══ -->
        <aside class="sidebar" :class="{ 'is-open': isMobileSidebarOpen }">
            <div class="sidebar-header">
                <div class="sb-brand">
                    <div class="sb-brand-icon">E</div>
                    <div>
                        <div class="sb-brand-name">ESPRIT</div>
                        <div class="sb-brand-sub">Gestion des Stages</div>
                    </div>
                </div>
            </div>

            <div class="sb-user-card">
                <div class="sb-user-avatar">{{ user.username ? user.username[0].toUpperCase() : '?' }}</div>
                <div class="sb-user-info">
                    <div class="sb-user-name">{{ user.username }}</div>
                    <div v-if="user.role === 'RH'" class="sb-user-email">Département : Service des stages</div>
                    <div v-else-if="user.role === 'encadrant'" class="sb-user-email">Département : {{ user.departement || 'Non renseigné' }}</div>
                    <div v-else-if="user.role === 'stagiaire'" class="sb-user-email">Département : {{ user.departement || 'Non renseigné' }}</div>
                    <div class="sb-user-email">{{ user.email }}</div>
                    <span :class="['role-badge', user.role==='stagiaire' ? 'role-badge--stagiaire' : (user.role==='encadrant' ? 'role-badge--encadrant' : 'role-badge--rh')]">{{ user.role }}</span>
                </div>
            </div>

            <nav class="sb-nav">
                <div class="sb-nav-label">Navigation</div>

                <template v-if="user.role === 'RH'">
                    <a href="javascript:void(0)" @click.prevent="navigateTo('dashboard')" :class="['sb-nav-item', activeSection==='dashboard' && 'sb-nav-item--active']">
                        <i class="fas fa-th-large"></i><span>Tableau de bord</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('attestations')" :class="['sb-nav-item', activeSection==='attestations' && 'sb-nav-item--active']">
                        <i class="fas fa-certificate"></i><span>Attestations</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('affectations')" :class="['sb-nav-item', activeSection==='affectations' && 'sb-nav-item--active']">
                        <i class="fas fa-link"></i><span>Affectations</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('stagiaires')" :class="['sb-nav-item', activeSection==='stagiaires' && 'sb-nav-item--active']">
                        <i class="fas fa-users"></i><span>Stagiaires</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('encadrants')" :class="['sb-nav-item', activeSection==='encadrants' && 'sb-nav-item--active']">
                        <i class="fas fa-chalkboard-teacher"></i><span>Encadrants</span>
                    </a>
                </template>

                <template v-else-if="user.role === 'encadrant'">
                    <a href="javascript:void(0)" @click.prevent="navigateTo('dashboard')" :class="['sb-nav-item', activeSection==='dashboard' && 'sb-nav-item--active']">
                        <i class="fas fa-th-large"></i><span>Tableau de bord</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('projets')" :class="['sb-nav-item', activeSection==='projets' && 'sb-nav-item--active']">
                        <i class="fas fa-tasks"></i><span>Mes Projets</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('rapports')" :class="['sb-nav-item', activeSection==='rapports' && 'sb-nav-item--active']">
                        <i class="fas fa-file-alt"></i><span>Rapports de stage</span>
                    </a>
                </template>

                <template v-else>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('dashboard')" :class="['sb-nav-item', activeSection==='dashboard' && 'sb-nav-item--active']">
                        <i class="fas fa-th-large"></i><span>Tableau de bord</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('attestations')" :class="['sb-nav-item', activeSection==='attestations' && 'sb-nav-item--active']">
                        <i class="fas fa-certificate"></i><span>Attestation</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('mon-projet')" :class="['sb-nav-item', activeSection==='mon-projet' && 'sb-nav-item--active']">
                        <i class="fas fa-project-diagram"></i><span>Mon Projet</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('rapport')" :class="['sb-nav-item', activeSection==='rapport' && 'sb-nav-item--active']">
                        <i class="fas fa-file-alt"></i><span>Mon Rapport</span>
                    </a>
                    <a href="javascript:void(0)" @click.prevent="navigateTo('dossier')" :class="['sb-nav-item', activeSection==='dossier' && 'sb-nav-item--active']">
                        <i class="fas fa-upload"></i><span>Dossier Numérique</span>
                    </a>
                </template>

                <div class="sb-nav-label" style="margin-top:16px;">Outils</div>

                <!-- MON PROFIL (Lecture seule) -->
                <a href="javascript:void(0)" @click.prevent="navigateTo('mon-profil')" :class="['sb-nav-item', activeSection==='mon-profil' && 'sb-nav-item--active']">
                    <i class="fas fa-id-card"></i><span>Mon Profil</span>
                </a>

                <a href="javascript:void(0)" @click.prevent="navigateTo('chatbot')" :class="['sb-nav-item', activeSection==='chatbot' && 'sb-nav-item--active']">
                    <i class="fas fa-comments"></i><span>Assistant IA</span>
                </a>
            </nav>

            <div class="sb-footer">
                <div class="sb-nav-utility sb-nav-utility--footer">
                    <span class="sb-nav-utility-title">Compte et suivi</span>
                    <a href="javascript:void(0)" @click.prevent="openPasswordModal" class="sb-nav-utility-item">
                        <i class="fas fa-key"></i>
                        <span>Mot de passe</span>
                    </a>
                    <a v-if="user.role === 'admin' || user.role === 'RH'"
                       href="javascript:void(0)"
                       @click.prevent="fetchChatbotStats()"
                       class="sb-nav-utility-item">
                        <i class="fas fa-chart-bar"></i>
                        <span>Stats Chatbot</span>
                    </a>
                </div>
                <button class="sb-logout-btn" @click="logout">
                    <i class="fas fa-sign-out-alt"></i> Déconnexion
                </button>
                <div class="sb-footer-brand">© {{ currentYear }} ESPRIT — Gestion des stages</div>
            </div>
        </aside>

        <!-- ═══ MAIN CONTENT ═══ -->
        <main class="main-content" id="main-content" tabindex="-1">
            <!-- Enterprise Sticky Topbar -->
            <header class="topbar">
                <div class="topbar-left">
                    <button class="topbar-mobile-toggle" @click="toggleMobileSidebar" aria-label="Ouvrir le menu de navigation">
                        <i class="fas fa-bars"></i>
                    </button>
                    <nav aria-label="Fil d'Ariane" class="topbar-breadcrumb">
                        <span><i class="fas fa-graduation-cap"></i> ESPRIT</span>
                        <span class="crumb-sep">/</span>
                        <span class="crumb-active">{{ currentSectionTitle }}</span>
                    </nav>
                </div>
                <div class="topbar-right">
                    <span :class="['role-badge', user.role==='stagiaire' ? 'role-badge--stagiaire' : (user.role==='encadrant' ? 'role-badge--encadrant' : 'role-badge--rh')]">
                        {{ user.role }}
                    </span>
                    <button class="topbar-action-btn" @click="toggleTheme" :aria-label="theme==='dark' ? 'Passer au thème clair' : 'Passer au thème sombre'" title="Changer de thème">
                        <i :class="theme === 'dark' ? 'fas fa-sun text-warning' : 'fas fa-moon'"></i>
                        <span>{{ theme === 'dark' ? 'Clair' : 'Sombre' }}</span>
                    </button>
                    <div class="topbar-user-pill">
                        <div class="topbar-user-avatar">{{ user.username ? user.username[0].toUpperCase() : '?' }}</div>
                        <span class="topbar-user-name">{{ user.username }}</span>
                    </div>
                </div>
            </header>

            <div class="main-content-body">
                <div v-if="appNotice.text" :class="appNotice.type === 'success' ? 'success' : 'error'" style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px;">
                    <span>{{ appNotice.text }}</span>
                    <button class="btn btn-sm btn-secondary" @click="clearAppNotice">Fermer</button>
                </div>

                <!-- ============================================================ -->
                <!-- SECTION MON PROFIL (Design System ESPRIT) -->
                <!-- ============================================================ -->
                <div v-if="activeSection === 'mon-profil'" class="profil-dashboard-wrapper" style="width: 100%;">
                    <!-- Hero Banner ESPRIT -->
                    <div class="profile-hero">
                        <div class="profile-hero-content">
                            <div class="profile-hero-identity">
                                <div class="profile-avatar-large">
                                    {{ user.username ? user.username[0].toUpperCase() : '?' }}
                                </div>
                                <div>
                                    <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 6px; flex-wrap: wrap;">
                                        <h1 class="profile-hero-name">
                                            {{ user.prenom || '' }} {{ user.nom || '' }}
                                        </h1>
                                        <span class="role-badge role-badge--rh" style="background:#FFFFFF; color:var(--esprit-red); font-weight:800;">
                                            <i class="fas fa-user-shield" style="margin-right: 4px;"></i> {{ user.role }}
                                        </span>
                                    </div>
                                    <div class="profile-hero-meta">
                                        <span><i class="fas fa-at"></i> {{ user.username }}</span>
                                        <span>•</span>
                                        <span><i class="fas fa-envelope"></i> {{ user.email }}</span>
                                    </div>
                                </div>
                            </div>

                            <div class="profile-hero-badge">
                                <i class="fas fa-lock" style="font-size: 1.4rem;"></i>
                                <div>
                                    <strong style="display: block; font-size: 0.95rem;">Profil en lecture seule</strong>
                                    <span style="font-size: 0.8125rem; opacity: 0.9;">Géré par l'administration ESPRIT</span>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- Grille d'Informations (2 Colonnes) -->
                    <div class="profile-grid">
                        <!-- Colonne 1: Informations Personnelles -->
                        <div>
                            <h2 class="profile-column-title">
                                <i class="fas fa-user-circle"></i> Informations Personnelles
                            </h2>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-user"></i> Prénom</span>
                                <span class="info-tile-value">{{ user.prenom || 'Non renseigné' }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-signature"></i> Nom</span>
                                <span class="info-tile-value">{{ user.nom || 'Non renseigné' }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-at"></i> Nom d'utilisateur</span>
                                <span class="info-tile-value" style="color:var(--esprit-red-action); font-family:monospace;">{{ user.username || 'Non renseigné' }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-envelope"></i> Adresse Email</span>
                                <span class="info-tile-value">{{ user.email || 'Non renseignée' }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-id-card"></i> Numéro CIN</span>
                                <span class="info-tile-value">{{ user.cin || 'Non renseigné' }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-phone"></i> Téléphone</span>
                                <span class="info-tile-value">{{ user.phone || 'Non renseigné' }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-map-marker-alt"></i> Adresse Domicile</span>
                                <span class="info-tile-value">{{ user.adresse || 'Non renseignée' }}</span>
                            </div>
                        </div>

                        <!-- Colonne 2: Informations Professionnelles -->
                        <div>
                            <h2 class="profile-column-title">
                                <i class="fas fa-briefcase"></i> Informations Professionnelles
                            </h2>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-user-tag"></i> Rôle Système</span>
                                <span :class="['role-badge', user.role==='stagiaire' ? 'role-badge--stagiaire' : (user.role==='encadrant' ? 'role-badge--encadrant' : 'role-badge--rh')]">{{ user.role }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-building"></i> Département</span>
                                <span class="info-tile-value">{{ user.departement || 'Non renseigné' }}</span>
                            </div>
                            <div class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-user-cog"></i> Fonction</span>
                                <span class="info-tile-value">{{ user.fonction || 'Non renseignée' }}</span>
                            </div>
                            <div v-if="user.role === 'stagiaire'" class="info-tile">
                                <span class="info-tile-label"><i class="fas fa-graduation-cap"></i> Type de Stage</span>
                                <span class="info-tile-value">{{ user.type_stage || 'Non renseigné' }}</span>
                            </div>
                        </div>
                    </div>
                </div>





        <!-- ============================================================ -->
<!-- RH DASHBOARD -->
<!-- ============================================================ -->
<div v-if="activeSection !== 'mon-profil' && user.role === 'RH'" class="rh-dashboard">


    <!-- En-tête de bienvenue -->
    <div id="dashboard" class="dash-welcome">
        <div class="dash-welcome-left">
            <div class="dash-welcome-icon"><i class="fas fa-users-cog"></i></div>
            <div>
                <div class="dash-welcome-title">Bonjour, {{ user.username }}</div>
                <div class="dash-welcome-sub">Bienvenue dans votre Espace Service des stages : ESPRIT — Gestion des stages</div>
            </div>
        </div>
    </div>

    <!-- ============================================================ -->
    <!-- ATTESTATIONS DE STAGE -->

    <!-- ============================================================ -->
    <div id="attestations" class="card">
        <h3 class="card-header">
            <i class="fas fa-certificate"></i> Attestations de stage
            <span style="font-size:13px; font-weight:400; color:#6c757d; margin-left:10px;">
                ({{ attestationsStage.length }} demande(s))
            </span>
        </h3>
        <div class="card-body">
            <!-- Filtres & Recherche d'attestations -->
            <div class="table-toolbar">
                <div class="table-search-box">
                    <i class="fas fa-search"></i>
                    <input type="text" v-model="searchAttestationQuery" placeholder="Rechercher par stagiaire, sujet, CIN, entreprise..." aria-label="Rechercher des attestations">
                    <button v-if="searchAttestationQuery" @click="searchAttestationQuery = ''" class="btn btn-link btn-sm" aria-label="Effacer la recherche" style="border:none;background:none;color:var(--text-muted);cursor:pointer;padding:0 6px;">
                        <i class="fas fa-times"></i>
                    </button>
                </div>
                <div class="table-filter-group">
                    <select v-model="attestationFilter" class="form-control" aria-label="Filtrer par statut">
                        <option value="all">Tous les statuts ({{ attestationsStage.length }})</option>
                        <option value="en attente">⏳ En attente</option>
                        <option value="traitée">✅ Traitées</option>
                        <option value="émise">📄 Émises</option>
                        <option value="refusée">❌ Refusées</option>
                    </select>
                </div>
                <div class="table-count-badge">
                    <strong>{{ filteredAttestations.length }}</strong> sur {{ attestationsStage.length }}
                </div>
            </div>

            <div v-if="attestationsStage.length === 0" class="alert alert-info">
                <i class="fas fa-info-circle"></i> Aucune demande d'attestation pour le moment.
            </div>

            <div v-else-if="filteredAttestations.length === 0" class="empty-state">
                <i class="fas fa-search empty-icon"></i>
                <div class="empty-title">Aucun résultat trouvé</div>
                <p class="empty-text">Aucune attestation ne correspond à votre recherche ou filtre.</p>
                <button class="btn btn-secondary btn-sm" @click="searchAttestationQuery = ''; attestationFilter = 'all';">Réinitialiser les filtres</button>
            </div>

            <div class="table-responsive" v-else>
                <table class="table">
                <thead>
                    <tr>
                        <th>Nom et Prénom</th>
                        <th>Période</th>
                        <th>Statut</th>
                        <th>Commentaire RH</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    <tr v-for="a in filteredAttestations" :key="a.id">
                        <td>
                            <strong>
                                {{ a.stagiaire_prenom || '' }} {{ a.stagiaire_nom || '' }}
                                <span v-if="!a.stagiaire_prenom && !a.stagiaire_nom" style="color:#6c757d; font-weight:400;">
                                    ({{ a.stagiaire_username || 'Stagiaire #' + a.stagiaire_id }})
                                </span>
                            </strong>
                        </td>
                        <td>{{ a.date_debut || '?' }} → {{ a.date_fin || '?' }}</td>
                        <td>
                            <span v-if="a.statut === 'en attente'" class="badge bg-warning">En attente</span>
                            <span v-else-if="a.statut === 'traitée' || a.statut === 'émise'" class="badge bg-success">Traitée</span>
                            <span v-else-if="a.statut === 'refusée'" class="badge bg-danger">Refusée</span>
                            <span v-else class="badge bg-secondary">{{ a.statut || 'Inconnu' }}</span>
                        </td>
                        <td>
                            <div v-if="a.commentaire_rh"
                                 class="comment-display"
                                 :class="{
                                     'comment-info': !isUrgent(a.commentaire_rh) && !isWarning(a.commentaire_rh),
                                     'comment-warning': isWarning(a.commentaire_rh),
                                     'comment-danger': isUrgent(a.commentaire_rh)
                                 }">
                                <i class="fas fa-comment" style="font-size:10px; opacity:0.7;"></i>
                                <span>{{ a.commentaire_rh }}</span>
                            </div>
                            <span v-else class="comment-empty">
                                <i class="fas fa-minus-circle" style="font-size:10px;"></i>
                                Aucun commentaire
                            </span>
                        </td>
                        <td>
                            <div class="d-flex flex-column" style="gap:4px;">
                                <div class="d-flex flex-row" style="gap:4px;">
                                    <button v-if="a.statut === 'émise' || a.statut === 'traitée'" class="btn btn-outline-secondary btn-sm" title="Télécharger PDF" @click="telechargerAttestationPDF(a.id)">
                                        <i class="fas fa-file-pdf"></i>
                                    </button>
                                    <button class="btn btn-outline-primary btn-sm" title="Modifier" @click="openEditAttestationModal(a)">
                                        <i class="fas fa-edit"></i>
                                    </button>
                                    <button class="btn btn-outline-danger btn-sm" title="Supprimer" @click="supprimerAttestation(a.id)">
                                        <i class="fas fa-trash"></i>
                                    </button>
                                    <button class="btn btn-outline-info btn-sm" title="Ajouter/Modifier un commentaire" @click="openCommentModal(a)">
                                        <i class="fas fa-comment"></i>
                                    </button>
                                    <button class="btn btn-outline-dark btn-sm" title="Historique d'audit" @click="openAuditModal(a)">
                                        <i class="fas fa-history"></i>
                                    </button>
                                </div>

                                <!-- Zone de traitement pour les attestations en attente -->
                                <div v-if="a.statut === 'en attente'">
                                    <button class="btn btn-success btn-sm w-100 mt-1" @click="attestationRHActionId = a.id">
                                        <i class="fas fa-check-circle"></i> Traiter
                                    </button>

                                    <div v-if="attestationRHActionId === a.id" class="mt-2 p-3" style="background:#f8f9fa;border-radius:6px;border:1px solid #dee2e6;">
                                        <div class="form-group mb-3">
                                            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">
                                                <i class="fas fa-comment"></i> Commentaire
                                                <span style="color:#dc3545;font-size:12px;font-weight:400;">(obligatoire pour un refus)</span>
                                            </label>
                                            <textarea
                                                v-model="attestationRHComment"
                                                class="form-control"
                                                placeholder="Motif du refus (obligatoire si vous refusez)"
                                                rows="3"
                                                style="resize:vertical;"
                                            ></textarea>
                                            <small class="text-muted" style="font-size:11px;">
                                                <i class="fas fa-info-circle"></i>
                                                Le commentaire est <strong style="color:#dc3545;">obligatoire</strong> si vous choisissez "Refuser".
                                                Pour "Émettre", aucun commentaire n'est requis.
                                            </small>
                                        </div>

                                        <div class="d-flex flex-wrap" style="gap:6px;">
                                            <button class="btn btn-success btn-sm" @click="traiterAttestationStage(a.id, 'émise')" style="flex:1;min-width:80px;">
                                                <i class="fas fa-check"></i> Émettre
                                            </button>
                                            <button class="btn btn-danger btn-sm" @click="traiterAttestationStage(a.id, 'refusée')" style="flex:1;min-width:80px;">
                                                <i class="fas fa-times"></i> Refuser
                                            </button>
                                            <button class="btn btn-secondary btn-sm" @click="attestationRHActionId = null; attestationRHComment = '';" style="flex:1;min-width:80px;">
                                                <i class="fas fa-times"></i> Annuler
                                            </button>
                                        </div>

                                        <div v-if="attestationError && attestationRHActionId === a.id" class="error mt-2" style="font-size:13px;padding:8px 12px;background:#f8d7da;border-radius:4px;color:#721c24;border:1px solid #f5c6cb;">
                                            <i class="fas fa-exclamation-circle"></i> {{ attestationError }}
                                        </div>
                                    </div>
                                </div>

                                <!-- Statut : Attestation émise -->
                                <div v-else-if="a.statut === 'traitée' || a.statut === 'émise'" class="mt-1">
                                    <span class="badge bg-success" style="font-size:12px;padding:5px 10px;">
                                        <i class="fas fa-check-circle"></i> Attestation émise
                                    </span>
                                    <div v-if="a.commentaire_rh" style="font-size:12px;color:#6c757d;margin-top:4px;padding:4px 8px;background:#f1f1f1;border-radius:4px;">
                                        <i class="fas fa-comment" style="color:#28a745;"></i> {{ a.commentaire_rh }}
                                    </div>
                                </div>

                                <!-- Statut : Refusée -->
                                <div v-else-if="a.statut === 'refusée'" class="mt-1">
                                    <span class="badge bg-danger" style="font-size:12px;padding:5px 10px;">
                                        <i class="fas fa-times-circle"></i> Demande refusée
                                    </span>
                                    <div v-if="a.commentaire_rh" style="font-size:12px;color:#6c757d;margin-top:4px;padding:4px 8px;background:#f1f1f1;border-radius:4px;">
                                        <i class="fas fa-comment" style="color:#dc3545;"></i> {{ a.commentaire_rh }}
                                    </div>
                                </div>
                            </div>
                        </td>
                    </tr>
                </tbody>
            </table>
            </div>

            <div v-if="attestationError" class="error mt-2" style="padding:10px 15px;background:#f8d7da;border-radius:4px;color:#721c24;border:1px solid #f5c6cb;">
                <i class="fas fa-exclamation-circle"></i> {{ attestationError }}
            </div>
            <div v-if="attestationSuccess" class="success mt-2" style="padding:10px 15px;background:#d4edda;border-radius:4px;color:#155724;border:1px solid #c3e6cb;">
                <i class="fas fa-check-circle"></i> {{ attestationSuccess }}
            </div>
        </div>
    </div>

<!-- ============================================================ -->
<!-- AFFECTER UN STAGIAIRE À UN ENCADRANT -->
<!-- ============================================================ -->
<div id="affectations" class="card">
    <h3 class="card-header" style="display: flex; align-items: center; justify-content: space-between;">
        <div style="display: flex; align-items: center; gap: 10px;">
            <i class="fas fa-user-plus" style="color: var(--esprit-red);"></i>
            <span>Affecter un stagiaire à un encadrant</span>
        </div>
        <span class="badge" :class="stagiairesDisponiblesList.length > 0 ? 'bg-primary' : 'bg-secondary'">
            {{ stagiairesDisponiblesList.length }} stagiaire{{ stagiairesDisponiblesList.length > 1 ? 's' : '' }} disponible{{ stagiairesDisponiblesList.length > 1 ? 's' : '' }}
        </span>
    </h3>
    <div class="card-body">
        <!-- Messages de statut -->
        <div v-if="affectError" class="alert alert-danger d-flex align-items-center gap-2 mb-3" style="background: var(--danger-bg); border: 1px solid var(--danger-border); color: var(--danger-color); padding: 10px 14px; border-radius: 6px; font-size: 13px;">
            <i class="fas fa-exclamation-circle" style="flex-shrink:0;"></i>
            <span style="flex:1;">{{ affectError }}</span>
            <button type="button" @click="affectError = ''" style="background:none; border:none; color:inherit; cursor:pointer;" title="Fermer"><i class="fas fa-times"></i></button>
        </div>
        <div v-if="affectSuccess" class="alert alert-success d-flex align-items-center gap-2 mb-3" style="background: var(--success-bg); border: 1px solid var(--success-border); color: var(--success-color); padding: 10px 14px; border-radius: 6px; font-size: 13px;">
            <i class="fas fa-check-circle" style="flex-shrink:0;"></i>
            <span style="flex:1;">{{ affectSuccess }}</span>
            <button type="button" @click="affectSuccess = ''" style="background:none; border:none; color:inherit; cursor:pointer;" title="Fermer"><i class="fas fa-times"></i></button>
        </div>

        <!-- FORMULAIRE D'AFFECTATION -->
        <form @submit.prevent="affecterStagiaireEncadrant" class="affect-form-grid" style="display: flex; flex-direction: row; flex-wrap: wrap; gap: 16px; align-items: flex-start; width: 100%;">
            
            <!-- Champ 1 : Stagiaire -->
            <div class="affect-field-group" style="flex: 1 1 280px; min-width: 260px; display: flex; flex-direction: column;">
                <label for="affect-stagiaire-select" class="affect-field-label" style="display: flex; justify-content: space-between; align-items: center; font-weight: 600; font-size: 13px; margin-bottom: 6px; min-height: 20px;">
                    <span><i class="fas fa-user-graduate" style="color: var(--esprit-red); margin-right: 4px;"></i> Stagiaire <span style="color: var(--esprit-red);" title="Obligatoire">*</span></span>
                    <span v-if="stagiairesDisponiblesList.length > 0" class="text-muted" style="font-size: 11px; font-weight: normal; text-transform: none;">
                        {{ stagiairesDisponiblesList.length }} disponible{{ stagiairesDisponiblesList.length > 1 ? 's' : '' }}
                    </span>
                </label>
                <select
                    id="affect-stagiaire-select"
                    v-model="affectForm.stagiaire_id"
                    class="form-control"
                    :disabled="affectLoading || stagiairesDisponiblesList.length === 0"
                    style="height: 40px;"
                    required
                >
                    <option value="">-- Choisir un stagiaire disponible --</option>
                    <option v-for="s in stagiairesDisponiblesList" :key="'st-' + s.id" :value="s.id">
                        {{ s.prenom || '' }} {{ s.nom || '' }} (@{{ s.username }}){{ s.departement ? ' — ' + s.departement : '' }}
                    </option>
                </select>

                <!-- Information contextuelle stagiaire -->
                <small v-if="stagiairesDisponiblesList.length === 0" class="affect-field-hint affect-field-hint--warning">
                    <i class="fas fa-exclamation-triangle"></i> Aucun stagiaire en attente d'affectation
                </small>
                <small v-else-if="selectedStagiaireForAffectation" class="affect-field-hint">
                    <i class="fas fa-info-circle"></i>
                    <span>Email : {{ selectedStagiaireForAffectation.email || '-' }}{{ selectedStagiaireForAffectation.type_stage ? ' · ' + selectedStagiaireForAffectation.type_stage : '' }}</span>
                </small>
                <small v-else class="affect-field-hint">
                    <i class="fas fa-arrow-up"></i> Sélectionnez l'étudiant à rattacher
                </small>
            </div>
            
            <!-- Champ 2 : Encadrant -->
            <div class="affect-field-group" style="flex: 1 1 280px; min-width: 260px; display: flex; flex-direction: column;">
                <label for="affect-encadrant-select" class="affect-field-label" style="display: flex; justify-content: space-between; align-items: center; font-weight: 600; font-size: 13px; margin-bottom: 6px; min-height: 20px;">
                    <span><i class="fas fa-chalkboard-teacher" style="color: var(--esprit-red); margin-right: 4px;"></i> Encadrant référent <span style="color: var(--esprit-red);" title="Obligatoire">*</span></span>
                    <span class="text-muted" style="font-size: 11px; font-weight: normal; text-transform: none;">
                        Quota : 5 max.
                    </span>
                </label>
                <select
                    id="affect-encadrant-select"
                    v-model="affectForm.encadrant_id"
                    class="form-control"
                    :disabled="affectLoading || encadrants.length === 0"
                    style="height: 40px;"
                    required
                >
                    <option value="">-- Choisir un encadrant --</option>
                    <option 
                        v-for="e in encadrants" 
                        :key="'enc-' + e.id" 
                        :value="e.id"
                        :disabled="(e.stagiaires_count || 0) >= 5"
                    >
                        {{ e.prenom || '' }} {{ e.nom || '' }} (@{{ e.username }}) — {{ e.stagiaires_count || 0 }}/5{{ (e.stagiaires_count || 0) >= 5 ? ' (Complet)' : '' }}
                    </option>
                </select>

                <!-- Information contextuelle encadrant -->
                <small v-if="selectedEncadrantForAffectation" class="affect-field-hint" :class="(selectedEncadrantForAffectation.stagiaires_count || 0) >= 5 ? 'affect-field-hint--danger' : 'affect-field-hint--success'">
                    <i :class="(selectedEncadrantForAffectation.stagiaires_count || 0) >= 5 ? 'fas fa-exclamation-triangle' : 'fas fa-check-circle'"></i>
                    <span v-if="(selectedEncadrantForAffectation.stagiaires_count || 0) >= 5">Quota atteint (5/5 stagiaires affectés)</span>
                    <span v-else>{{ 5 - (selectedEncadrantForAffectation.stagiaires_count || 0) }} place(s) disponible(s) sur 5</span>
                </small>
                <small v-else class="affect-field-hint">
                    <i class="fas fa-info-circle"></i> Disponibilité maximale : 5 stagiaires par encadrant
                </small>
            </div>
            
            <!-- Bouton Affecter -->
            <div class="affect-field-group affect-form-action" style="flex: 0 0 auto; display: flex; flex-direction: column;">
                <label class="affect-field-label" style="visibility: hidden; height: 20px; margin-bottom: 6px;" aria-hidden="true">&nbsp;</label>
                <button 
                    type="submit"
                    class="btn btn-primary" 
                    :disabled="affectLoading || !affectForm.stagiaire_id || !affectForm.encadrant_id || (selectedEncadrantForAffectation && (selectedEncadrantForAffectation.stagiaires_count || 0) >= 5)"
                    style="
                        height: 40px;
                        padding: 0 24px;
                        border-radius: 6px;
                        font-size: 14px;
                        font-weight: 600;
                        display: inline-flex;
                        align-items: center;
                        justify-content: center;
                        gap: 8px;
                        white-space: nowrap;
                    "
                    title="Enregistrer l'affectation du stagiaire à l'encadrant"
                >
                    <i v-if="affectLoading" class="fas fa-spinner fa-spin"></i>
                    <i v-else class="fas fa-link"></i>
                    <span>{{ affectLoading ? 'Affectation...' : 'Affecter' }}</span>
                </button>
            </div>
        </form>

        <!-- INDICATEURS ESPACÉS : ENCADRANTS, STAGIAIRES, AFFECTATIONS, AFFECTATIONS EN COURS -->
        <div class="affect-kpi-grid" style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 18px; margin: 24px 0 16px 0; width: 100%;">
            <!-- 1. Nombre des encadrants -->
            <div class="kpi-card" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 18px 20px; display: flex; align-items: center; justify-content: space-between; gap: 14px; box-shadow: var(--shadow-xs);">
                <div class="kpi-info" style="display: flex; flex-direction: column;">
                    <span class="kpi-number" style="font-size: 1.75rem; font-weight: 900; color: var(--text-primary); line-height: 1.1;">{{ encadrants.length }}</span>
                    <span class="kpi-label" style="font-size: 0.75rem; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.05em; margin-top: 6px;">Nombre des encadrants</span>
                </div>
                <div class="kpi-icon-wrap kpi-icon-wrap--red" style="width: 46px; height: 46px; border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; font-size: 1.25rem; flex-shrink: 0; background: var(--esprit-red-subtle); color: var(--esprit-red-action);">
                    <i class="fas fa-chalkboard-teacher"></i>
                </div>
            </div>

            <!-- 2. Nombre des stagiaires -->
            <div class="kpi-card" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 18px 20px; display: flex; align-items: center; justify-content: space-between; gap: 14px; box-shadow: var(--shadow-xs);">
                <div class="kpi-info" style="display: flex; flex-direction: column;">
                    <span class="kpi-number" style="font-size: 1.75rem; font-weight: 900; color: var(--text-primary); line-height: 1.1;">{{ students.length }}</span>
                    <span class="kpi-label" style="font-size: 0.75rem; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.05em; margin-top: 6px;">Nombre des stagiaires</span>
                    <small style="font-size: 11px; color: var(--text-muted); margin-top: 3px;">
                        {{ stagiairesDisponiblesList.length }} disponible{{ stagiairesDisponiblesList.length > 1 ? 's' : '' }}
                    </small>
                </div>
                <div class="kpi-icon-wrap kpi-icon-wrap--blue" style="width: 46px; height: 46px; border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; font-size: 1.25rem; flex-shrink: 0; background: var(--info-bg); color: var(--info-color);">
                    <i class="fas fa-user-graduate"></i>
                </div>
            </div>

            <!-- 3. Nombre des affectations -->
            <div class="kpi-card" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 18px 20px; display: flex; align-items: center; justify-content: space-between; gap: 14px; box-shadow: var(--shadow-xs);">
                <div class="kpi-info" style="display: flex; flex-direction: column;">
                    <span class="kpi-number" style="font-size: 1.75rem; font-weight: 900; color: var(--text-primary); line-height: 1.1;">{{ affectations.length }}</span>
                    <span class="kpi-label" style="font-size: 0.75rem; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.05em; margin-top: 6px;">Nombre des affectations</span>
                </div>
                <div class="kpi-icon-wrap kpi-icon-wrap--amber" style="width: 46px; height: 46px; border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; font-size: 1.25rem; flex-shrink: 0; background: var(--warning-bg); color: var(--warning-color);">
                    <i class="fas fa-handshake"></i>
                </div>
            </div>

            <!-- 4. Nombre des affectations en cours -->
            <div class="kpi-card" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 18px 20px; display: flex; align-items: center; justify-content: space-between; gap: 14px; box-shadow: var(--shadow-xs);">
                <div class="kpi-info" style="display: flex; flex-direction: column;">
                    <span class="kpi-number" style="font-size: 1.75rem; font-weight: 900; color: var(--text-primary); line-height: 1.1;">{{ affectations.length }}</span>
                    <span class="kpi-label" style="font-size: 0.75rem; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.05em; margin-top: 6px;">Affectations en cours</span>
                    <small v-if="filteredAffectations.length !== affectations.length" style="font-size: 11px; color: var(--text-muted); margin-top: 3px;">
                        {{ filteredAffectations.length }} affichée{{ filteredAffectations.length > 1 ? 's' : '' }}
                    </small>
                </div>
                <div class="kpi-icon-wrap kpi-icon-wrap--green" style="width: 46px; height: 46px; border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; font-size: 1.25rem; flex-shrink: 0; background: var(--success-bg); color: var(--success-color);">
                    <i class="fas fa-link"></i>
                </div>
            </div>
        </div>

        <!-- Statut contextuel de sélection -->
        <div v-if="affectForm.stagiaire_id && affectForm.encadrant_id" class="p-2 px-3 rounded border mb-3" :style="selectedEncadrantForAffectation && (selectedEncadrantForAffectation.stagiaires_count || 0) >= 5 ? 'background: var(--danger-bg); border-color: var(--danger-border); color: var(--danger-color); font-size: 13px;' : 'background: var(--success-bg); border-color: var(--success-border); color: var(--success-color); font-size: 13px; font-weight: 600;'">
            <span v-if="!selectedEncadrantForAffectation || (selectedEncadrantForAffectation.stagiaires_count || 0) < 5">
                <i class="fas fa-check-circle"></i> Sélection prête à être validée
            </span>
            <span v-else>
                <i class="fas fa-exclamation-triangle"></i> Encadrant sélectionné complet (5/5)
            </span>
        </div>

        <!-- TABLEAU DES AFFECTATIONS ACTIVES (STAGIAIRE ET ENCADRANT RÉFÉRENT DE FAÇON HORIZONTALE) -->
        <div class="mt-4 pt-3 border-top">
            <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-3">
                <h4 style="margin: 0; font-size: 15px; font-weight: 700; display: flex; align-items: center; gap: 8px;">
                    <i class="fas fa-list-alt" style="color: var(--esprit-red);"></i>
                    <span>Affectations en cours</span>
                    <span class="badge bg-secondary" style="font-size: 12px; font-weight: normal;">
                        {{ filteredAffectations.length }} sur {{ affectations.length }}
                    </span>
                </h4>
                <div class="d-flex align-items-center gap-2" style="flex-wrap: wrap;">
                    <div style="min-width: 180px;">
                        <input 
                            v-model="affectationsSearch" 
                            type="text" 
                            class="form-control form-control-sm" 
                            placeholder="🔍 Rechercher (nom, email)..." 
                            style="font-size: 12px; height: 32px;"
                        />
                    </div>
                    <div style="min-width: 160px;">
                        <select v-model="affectationsEncadrantFilter" class="form-control form-control-sm" style="font-size: 12px; height: 32px;">
                            <option value="">Tous les encadrants</option>
                            <option v-for="e in encadrants" :key="'aff-filter-enc-' + e.id" :value="e.id">
                                {{ e.prenom ? e.prenom + ' ' + e.nom : e.username }}
                            </option>
                        </select>
                    </div>
                    <button class="btn btn-outline-secondary btn-sm" @click="resetAffectationFilters()" title="Réinitialiser les filtres" style="height: 32px; padding: 0 10px;">
                        <i class="fas fa-undo"></i>
                    </button>
                </div>
            </div>

            <div class="table-responsive" v-if="filteredAffectations.length > 0">
                <table class="table align-middle">
                    <thead>
                        <tr>
                            <th style="min-width: 200px;">
                                <i class="fas fa-user-graduate" style="color: var(--esprit-red); margin-right: 4px;"></i> Stagiaire
                            </th>
                            <th style="min-width: 200px;">
                                <i class="fas fa-chalkboard-teacher" style="color: var(--esprit-red); margin-right: 4px;"></i> Encadrant référent
                            </th>
                            <th style="min-width: 130px;">
                                <i class="fas fa-calendar-alt" style="color: var(--text-muted); margin-right: 4px;"></i> Date
                            </th>
                            <th style="min-width: 120px; text-align: center;">Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr v-for="aff in filteredAffectations" :key="'aff-row-' + aff.id">
                            <td>
                                <div style="font-weight: 600; color: var(--text-primary);">
                                    {{ aff.stagiaire_prenom || '' }} {{ aff.stagiaire_nom || '' }}
                                    <span v-if="!aff.stagiaire_prenom && !aff.stagiaire_nom">@{{ aff.stagiaire_username }}</span>
                                </div>
                                <div v-if="aff.stagiaire_email" style="font-size: 12px; color: var(--text-muted);">
                                    <a :href="'mailto:' + aff.stagiaire_email" style="color: inherit; text-decoration: underline;">
                                        {{ aff.stagiaire_email }}
                                    </a>
                                </div>
                            </td>
                            <td>
                                <div style="font-weight: 600; color: var(--text-primary);">
                                    {{ aff.encadrant_prenom || '' }} {{ aff.encadrant_nom || '' }}
                                    <span v-if="!aff.encadrant_prenom && !aff.encadrant_nom">@{{ aff.encadrant_username }}</span>
                                </div>
                                <div v-if="aff.encadrant_email" style="font-size: 12px; color: var(--text-muted);">
                                    <a :href="'mailto:' + aff.encadrant_email" style="color: inherit; text-decoration: underline;">
                                        {{ aff.encadrant_email }}
                                    </a>
                                </div>
                            </td>
                            <td style="font-size: 13px; color: var(--text-secondary);">
                                {{ formatDate(aff.created_at) }}
                            </td>
                            <td style="text-align: center;">
                                <button 
                                    class="btn btn-sm btn-outline-danger" 
                                    @click="desaffecterStagiaireEncadrant(aff.id)" 
                                    title="Désaffecter ce stagiaire"
                                    style="padding: 4px 10px; font-size: 12px; display: inline-flex; align-items: center; gap: 4px;"
                                >
                                    <i class="fas fa-unlink"></i>
                                    <span>Désaffecter</span>
                                </button>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <div v-else-if="affectations.length === 0" class="text-center text-muted p-3 bg-light rounded" style="font-size: 13px;">
                <i class="fas fa-info-circle"></i> Aucune affectation enregistrée pour le moment.
            </div>
            <div v-else class="text-center text-muted p-3 bg-light rounded" style="font-size: 13px;">
                <i class="fas fa-search"></i> Aucune affectation ne correspond à vos critères de recherche.
            </div>
        </div>
    </div>
</div>

    <!-- ============================================================ -->
    <!-- LISTE DES STAGIAIRES -->
    <!-- ============================================================ -->
    <div class="card">
        <h3 class="card-header" style="display: flex; align-items: center; gap: 10px; text-align: left; justify-content: flex-start;">
            <i class="fas fa-graduation-cap" style="color: #ED1C24;"></i>
            <span>Liste des stagiaires</span>
            <span style="font-size:13px; font-weight:400; color:#6c757d; margin-left:auto;">
                ({{ filteredStudents.length }} stagiaire(s))
            </span>
        </h3>
        <div class="card-body">
            <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
                <div style="flex:2; min-width:180px;">
                    <input
                        v-model="studentsSearch"
                        type="text"
                        class="form-control"
                        placeholder="🔍 Rechercher..."
                        style="font-size:14px;"
                    />
                </div>
                <div style="flex:1; min-width:150px;">
                    <select v-model="studentsDepartementFilter" class="form-control" style="font-size:14px;">
                        <option value="">📁 Tous les départements</option>
                        <option v-for="dep in departementOptionsForFilter" :key="'filter-dep-' + dep" :value="dep">
                            {{ dep }}
                        </option>
                    </select>
                </div>
                <div style="flex:1; min-width:150px;">
                    <select v-model="studentsTypeStageFilter" class="form-control" style="font-size:14px;">
                        <option value="">📋 Tous les types</option>
                        <option v-for="type in typeStageOptionsForFilter" :key="'filter-type-' + type" :value="type">
                            {{ type }}
                        </option>
                    </select>
                </div>
                <button class="btn btn-outline-secondary btn-sm" @click="resetFilters()" title="Réinitialiser les filtres">
                    <i class="fas fa-undo"></i>
                </button>
            </div>

            <div class="table-responsive">
                <table class="table">
                <thead>
                    <tr>
                        <th>Nom et Prénom</th>
                        <th>Email</th>
                        <th>Département</th>
                        <th>Type de stage</th>
                        <th>Dossier numérique</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    <tr v-for="s in filteredStudents" :key="s.id">
                        <td>
                            <a href="javascript:void(0)" @click.prevent="openEditModal(s, 'stagiaire')" style="color:var(--esprit-red-action); font-weight:600; text-decoration:none; cursor:pointer;">
                                {{ s.prenom || '' }} {{ s.nom || '' }}
                                <span v-if="!s.prenom && !s.nom" style="color:#6c757d; font-weight:400; font-size:12px;">
                                    ({{ s.username }})
                                </span>
                            </a>
                            <br>
                        </td>
                        <td>
                            <a :href="'mailto:' + s.email" style="color:#1a1a1a; font-weight:700; text-decoration:underline; cursor:pointer;">
                                {{ s.email }}
                            </a>
                        </td>
                        <td>{{ s.departement || '-' }}</td>
                        <td>{{ s.type_stage || '-' }}</td>
                        <td>
                            <a v-if="s.dossier_pdf_path" :href="'/pdfs/' + s.dossier_pdf_path" target="_blank" class="btn btn-outline-primary btn-sm">
                                <i class="fas fa-folder-open"></i> Ouvrir dossier
                            </a>
                            <span v-else class="badge bg-danger">Manquant</span>
                        </td>
                        <td>
                            <button class="btn btn-sm btn-secondary me-1" @click="openEditModal(s, 'stagiaire')">
                                <i class="fas fa-edit"></i>
                            </button>
                            <button class="btn btn-sm btn-danger" @click="askDeleteUser(s.id)">
                                <i class="fas fa-trash"></i>
                            </button>
                            <div v-if="confirmDeleteId === s.id" class="confirm-delete-popup">
                                <span>Confirmer ?</span>
                                <button class="btn btn-sm btn-danger" @click="deleteUser(s.id)">Oui</button>
                                <button class="btn btn-sm btn-secondary" @click="cancelDelete">Non</button>
                            </div>
                        </td>
                    </tr>
                    <tr v-if="filteredStudents.length === 0">
                        <td colspan="6" class="text-center">Aucun stagiaire trouvé</td>
                    </tr>
                </tbody>
            </table>
            </div>
        </div>
    </div>

    <!-- ============================================================ -->
    <!-- LISTE DES ENCADRANTS -->
    <!-- ============================================================ -->
    <div id="encadrants" class="card">
        <h3 class="card-header" style="display: flex; align-items: center; gap: 10px; text-align: left; justify-content: flex-start;">
            <i class="fas fa-chalkboard-teacher" style="color: #ED1C24;"></i>
            <span>Liste des encadrants</span>
        </h3>
        <div class="card-body">
            <div class="form-group mb-2">
                <input
                    v-model="encadrantsSearch"
                    type="text"
                    class="form-control"
                    placeholder="Rechercher un encadrant (nom, email, département ou fonction)"
                />
            </div>
            <div class="table-responsive">
                <table class="table">
                <thead>
                    <tr>
                        <th>Nom et Prénom</th>
                        <th>Email</th>
                        <th>Département</th>
                        <th>Fonction</th>
                        <th>Stagiaires</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    <tr v-for="e in filteredEncadrants" :key="e.id">
                        <td>
                            <a href="javascript:void(0)"
                               @click.prevent="openEncadrantStagiairesModal(e)"
                               style="color:var(--esprit-red-action); font-weight:600; text-decoration:none; cursor:pointer;">
                                {{ e.prenom || '' }} {{ e.nom || '' }}
                                <span v-if="!e.prenom && !e.nom" style="color:#6c757d; font-weight:400; font-size:12px;">
                                    ({{ e.username }})
                                </span>
                            </a>
                            <br>
                        </td>
                        <td>
                            <a v-if="e && e.email" :href="'mailto:' + e.email" style="color:#1a1a1a; font-weight:700; text-decoration:underline; cursor:pointer;">
                                {{ e.email }}
                            </a>
                            <span v-else class="text-muted">Email non disponible</span>
                        </td>
                        <td>{{ e.departement || '-' }}</td>
                        <td>{{ e.fonction || '-' }}</td>
                        <td>
                            <div style="display:flex; align-items:center; gap:8px;">
                                <span style="font-weight:600; font-size:14px;">
                                    {{ e.stagiaires_count || 0 }} / 5
                                </span>
                                <div style="width:60px; height:6px; background:#e5e7eb; border-radius:3px; overflow:hidden;">
                                    <div
                                        :style="{
                                            width: ((e.stagiaires_count || 0) / 5 * 100) + '%',
                                            height: '6px',
                                            background: (e.stagiaires_count || 0) >= 5 ? '#dc2626' : '#22c55e',
                                            borderRadius: '3px'
                                        }"
                                    ></div>
                                </div>
                                <span v-if="(e.stagiaires_count || 0) >= 5" style="color:#dc2626; font-size:11px; font-weight:600;">
                                    ⚠️ Complet
                                </span>
                                <span v-else style="color:#6b7280; font-size:11px;">
                                    {{ 5 - (e.stagiaires_count || 0) }} restant(s)
                                </span>
                            </div>
                        </td>
                        <td>
                            <div style="display:flex; gap:4px; flex-wrap:wrap;">
                                <button class="btn btn-sm btn-secondary" @click="openEditModal(e, 'encadrant')" title="Modifier l'encadrant">
                                    <i class="fas fa-edit"></i>
                                </button>
                                <button class="btn btn-sm btn-danger" @click="askDeleteUser(e.id)" title="Supprimer l'encadrant">
                                    <i class="fas fa-trash"></i>
                                </button>
                            </div>
                            <div v-if="confirmDeleteId === e.id" class="confirm-delete-popup" style="margin-top:4px; padding:6px; background:#f8f9fa; border-radius:4px; border:1px solid #dee2e6;">
                                <span style="font-size:12px;">Confirmer ?</span>
                                <button class="btn btn-sm btn-danger" @click="deleteUser(e.id)">Oui</button>
                                <button class="btn btn-sm btn-secondary" @click="cancelDelete">Non</button>
                            </div>
                        </td>
                    </tr>
                    <tr v-if="filteredEncadrants.length === 0">
                        <td colspan="6" class="text-center">Aucun encadrant trouvé</td>
                    </tr>
                </tbody>
            </table>
            </div>
        </div>
    </div>
</div>

<!-- ============================================================ -->
<!-- ENCADRANT DASHBOARD -->
<!-- ============================================================ -->
<div v-else-if="activeSection !== 'mon-profil' && user.role === 'encadrant'">

    <!-- En-tête de bienvenue -->
    <div id="dashboard" class="dash-welcome">
        <div class="dash-welcome-left">
            <div class="dash-welcome-icon"><i class="fas fa-chalkboard-teacher"></i></div>
            <div>
                <div class="dash-welcome-title">Bienvenue {{ user.username }} dans votre espace encadrant</div>
                <div class="dash-welcome-sub">ESPRIT — Gestion des stages</div>
            </div>
        </div>
    </div>

    <!-- Projets et affectations -->
    <div id="projets" class="card">
        <h3 class="card-header" style="display: flex; align-items: center; justify-content: space-between;">
            <span style="display: flex; align-items: center; gap: 8px;">
                <i class="fas fa-tasks" style="color: #ED1C24;"></i>
                <span>Projets et affectations</span>
            </span>
            <button class="btn btn-primary btn-sm" @click="openProjetModal('create')">
                <i class="fas fa-plus"></i> Nouveau Projet
            </button>
        </h3>
        <div class="card-body">
            <div class="table-responsive" v-if="projets.length > 0">
                <table class="table align-middle">
                    <thead>
                        <tr>
                            <th style="min-width: 220px;">Sujet &amp; Description</th>
                            <th style="width: 120px;">Type</th>
                            <th style="min-width: 160px;">Technologies / Outils</th>
                            <th style="min-width: 180px;">Stagiaire(s) affecté(s)</th>
                            <th style="min-width: 200px; text-align: right;">Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr v-for="projet in projets" :key="projet.id">
                            <td>
                                <a href="javascript:void(0)" class="projet-title-link" @click.prevent="openProjetModal('edit', projet)" :title="'Modifier : ' + projet.titre">
                                    <i class="fas fa-folder" style="color: #ED1C24; margin-right: 4px;"></i>
                                    {{ projet.titre }}
                                </a>
                                <div v-if="projet.objet" class="projet-desc-snippet" :title="projet.objet">
                                    {{ projet.objet }}
                                </div>
                            </td>
                            <td>
                                <span class="badge" :class="getProjetTypeBadgeClass(projet.type)">
                                    {{ projet.type || 'Non spécifié' }}
                                </span>
                            </td>
                            <td>
                                <div v-if="projet.outils" style="display: flex; flex-wrap: wrap; gap: 4px;">
                                    <span v-for="tool in projet.outils.split(',')" :key="tool.trim()" class="projet-outils-tag">
                                        {{ tool.trim() }}
                                    </span>
                                </div>
                                <span v-else class="text-muted" style="font-size: 12px; font-style: italic;">Non renseigné</span>
                            </td>
                            <td>
                                <div v-if="getStagiairesAffectesPourProjet(projet.id).length > 0" class="projet-stagiaires-container">
                                    <span v-for="s in getStagiairesAffectesPourProjet(projet.id)" :key="'proj-st-' + s.id" class="projet-trainee-pill" :title="s.email || ''">
                                        <i class="fas fa-user-graduate" style="font-size: 10px;"></i>
                                        {{ s.username }}
                                    </span>
                                </div>
                                <span v-else class="text-muted" style="font-size: 12px; font-style: italic;">
                                    <i class="fas fa-user-slash" style="margin-right: 3px;"></i> Aucun stagiaire
                                </span>
                            </td>
                            <td>
                                <div class="projet-actions-group" style="justify-content: flex-end;">
                                    <button class="btn btn-sm btn-primary" @click="ouvrirAffectationDepuisProjet(projet)" title="Affecter un stagiaire à ce projet">
                                        <i class="fas fa-user-plus"></i> Affecter
                                    </button>
                                    <button v-if="getStagiairesAffectesPourProjet(projet.id).length > 0" 
                                            class="btn btn-sm btn-outline-danger" 
                                            @click="ouvrirDesaffectationDepuisProjet(projet)" 
                                            title="Désaffecter un stagiaire de ce projet">
                                        <i class="fas fa-user-minus"></i> Désaffecter
                                    </button>
                                    <button v-else 
                                            class="btn btn-sm btn-secondary" 
                                            disabled 
                                            title="Aucun stagiaire à désaffecter" 
                                            style="opacity: 0.45; cursor: not-allowed;">
                                        <i class="fas fa-user-minus"></i> Désaffecter
                                    </button>
                                    <button class="btn btn-sm btn-secondary" @click="openProjetModal('edit', projet)" title="Modifier les détails du projet">
                                        <i class="fas fa-edit"></i>
                                    </button>
                                    <button class="btn btn-sm btn-outline-danger" @click="deleteProjet(projet.id)" title="Supprimer ce projet" :disabled="projetDeleting">
                                        <i class="fas fa-trash"></i>
                                    </button>
                                </div>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <div v-else class="empty-state">
                <i class="fas fa-tasks empty-state-icon" style="color: #94a3b8;"></i>
                <div class="empty-state-title">Aucun projet créé pour le moment</div>
                <div class="empty-state-sub">Vous pouvez définir des sujets de stage (PFE, été, technicien) et y affecter vos stagiaires.</div>
                <button class="btn btn-primary btn-sm" @click="openProjetModal('create')" style="margin-top: 12px;">
                    <i class="fas fa-plus"></i> Créer votre premier projet
                </button>
            </div>
        </div>
    </div>

    <!-- Rapports de stage -->
    <div id="rapports" class="card">
        <h3 class="card-header" style="display: flex; align-items: center; gap: 10px; text-align: left; justify-content: flex-start;">
            <i class="fas fa-file-alt" style="color: #ED1C24;"></i>
            <span>Rapports de stage</span>
            <button class="btn btn-secondary btn-sm" @click="resetEncadrantRapportFilters" style="margin-left:auto;">
                <i class="fas fa-undo"></i> Réinitialiser
            </button>
        </h3>
        <div class="card-body">
            <!-- Indicateurs clés Encadrant -->
            <div class="kpi-row">
                <!-- Capacité stagiaires -->
                <div class="kpi-card">
                    <div class="kpi-icon" :class="mesStagiaires.length >= 5 ? 'kpi-icon--warning' : 'kpi-icon--primary'">
                        <i class="fas fa-users"></i>
                    </div>
                    <div class="kpi-content" style="flex:1;">
                        <div class="d-flex align-items-center justify-content-between">
                            <span class="kpi-value">{{ mesStagiaires.length }} / 5</span>
                            <span style="font-size:11px;font-weight:600;" :style="{ color: mesStagiaires.length >= 5 ? 'var(--danger-color)' : 'var(--success-color)' }">
                                {{ mesStagiaires.length >= 5 ? 'Complet' : (5 - mesStagiaires.length) + ' disp.' }}
                            </span>
                        </div>
                        <div style="width:100%;height:4px;background:#e5e7eb;border-radius:2px;overflow:hidden;margin-top:4px;">
                            <div 
                                :style="{
                                    width: Math.min((mesStagiaires.length / 5) * 100, 100) + '%',
                                    height: '4px',
                                    background: mesStagiaires.length >= 5 ? 'var(--danger-color)' : 'var(--success-color)',
                                    borderRadius: '2px',
                                    transition: 'width 0.3s ease'
                                }"
                            ></div>
                        </div>
                        <span class="kpi-label" style="margin-top:2px;">Capacité stagiaires</span>
                    </div>
                </div>

                <!-- Projets -->
                <div class="kpi-card">
                    <div class="kpi-icon kpi-icon--info">
                        <i class="fas fa-tasks"></i>
                    </div>
                    <div class="kpi-content">
                        <span class="kpi-value">{{ countProjetsEncadrant }}</span>
                        <span class="kpi-label">Projets créés</span>
                    </div>
                </div>

                <!-- Rapports reçus -->
                <div class="kpi-card">
                    <div class="kpi-icon kpi-icon--success">
                        <i class="fas fa-file-alt"></i>
                    </div>
                    <div class="kpi-content">
                        <span class="kpi-value">{{ countRapportsRecusEncadrant }}</span>
                        <span class="kpi-label">Rapports reçus</span>
                    </div>
                </div>

                <!-- Sans projet -->
                <div class="kpi-card" :style="countSansProjetEncadrant > 0 ? 'border-color: var(--warning-border); background: var(--warning-bg);' : ''">
                    <div class="kpi-icon" :class="countSansProjetEncadrant > 0 ? 'kpi-icon--warning' : ''">
                        <i class="fas fa-exclamation-triangle"></i>
                    </div>
                    <div class="kpi-content">
                        <span class="kpi-value" :style="countSansProjetEncadrant > 0 ? 'color: var(--warning-color);' : ''">{{ countSansProjetEncadrant }}</span>
                        <span class="kpi-label">Sans projet</span>
                    </div>
                </div>

                <!-- Sans rapport -->
                <div class="kpi-card" :style="countSansRapportEncadrant > 0 ? 'border-color: var(--border);' : ''">
                    <div class="kpi-icon">
                        <i class="fas fa-file"></i>
                    </div>
                    <div class="kpi-content">
                        <span class="kpi-value">{{ countSansRapportEncadrant }}</span>
                        <span class="kpi-label">Sans rapport</span>
                    </div>
                </div>
            </div>

            <!-- Filtres de recherche -->
            <div class="d-flex flex-wrap align-items-center" style="gap:8px;margin-bottom:12px;">
                <input
                    v-model="encadrantRapportSearch"
                    type="text"
                    class="form-control"
                    style="flex:1; min-width:180px; max-width:250px; padding:6px 12px; font-size:14px;"
                    placeholder="🔍 Rechercher..."
                >
                <select v-model="encadrantProjetFilter" class="form-control" style="width:auto; padding:6px 12px; font-size:14px;">
                    <option value="all">📋 Projets</option>
                    <option value="with">✅ Avec</option>
                    <option value="without">❌ Sans</option>
                </select>
                <select v-model="encadrantRapportFilter" class="form-control" style="width:auto; padding:6px 12px; font-size:14px;">
                    <option value="all">📄 Rapports</option>
                    <option value="has">✅ Avec</option>
                    <option value="none">❌ Sans</option>
                </select>
                <select v-model="encadrantTypeStageFilter" class="form-control" style="width:auto; padding:6px 12px; font-size:14px;">
                    <option value="all">📋 Tous les types</option>
                    <option value="Stage été">Stage été</option>
                    <option value="Stage technicien">Stage technicien</option>
                    <option value="PFE">PFE</option>
                </select>    
                <button class="btn btn-outline-secondary" @click="resetEncadrantRapportFilters" style="padding:6px 14px; font-size:14px;">
                    <i class="fas fa-undo"></i> Réinitialiser
                </button>
            </div>

            <div v-if="mesStagiaires.length === 0" class="text-muted" style="font-size:15px;">
                Aucun stagiaire affecté.
            </div>
            <div v-else>
                <div class="table-responsive" style="overflow-x:auto;">
                    <table class="table" style="font-size:14px; margin-bottom:0;">
                        <thead>
                            <tr style="background:#f8f9fa;">
                                <th style="padding:10px 8px; font-size:13px; text-transform:uppercase; color:#495057; font-weight:600; min-width:100px;">Stagiaire</th>
                                <th style="padding:10px 8px; font-size:13px; text-transform:uppercase; color:#495057; font-weight:600; min-width:140px;">Email</th>
                                <th style="padding:10px 8px; font-size:13px; text-transform:uppercase; color:#495057; font-weight:600; min-width:100px;">Type de stage</th>
                                <th style="padding:10px 8px; font-size:13px; text-transform:uppercase; color:#495057; font-weight:600; min-width:120px;">Projet</th>
                                <th style="padding:10px 8px; font-size:13px; text-transform:uppercase; color:#495057; font-weight:600; min-width:90px;">Statut</th>
                                <th style="padding:10px 8px; font-size:13px; text-transform:uppercase; color:#495057; font-weight:600; min-width:120px;">Rapports</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="s in filteredEncadrantRapports" :key="s.id" :style="getEncadrantRowStyle(s)">
                                <!-- Stagiaire -->
                                <td style="padding:8px; vertical-align:middle;">
                                    <strong style="font-size:14px; color:#1a1a1a;">{{ s.username }}</strong>
                                </td>
                                
                                <!-- Email cliquable -->
                                <td style="padding:8px; vertical-align:middle;">
                                    <a :href="'mailto:' + s.email" 
                                       style="color:#2563eb; text-decoration:underline; font-size:13px;">
                                        <i class="fas fa-envelope" style="font-size:11px; margin-right:4px;"></i>
                                        {{ s.email }}
                                    </a>
                                </td>
                                
                                <!-- Type de stage -->
                                <td style="padding:8px; vertical-align:middle;">
                                    <span class="badge" 
                                          :class="{
                                              'bg-danger': s.type_stage === 'PFE',
                                              'bg-warning text-dark': s.type_stage === 'Stage été',
                                              'bg-info text-white': s.type_stage === 'Stage technicien',
                                              'bg-secondary': !s.type_stage
                                          }"
                                          style="font-size:12px; padding:5px 12px; font-weight:500;">
                                        {{ s.type_stage || 'Non défini' }}
                                    </span>
                                </td>
                                
                                <!-- Projet -->
                                <td style="padding:8px; vertical-align:middle;">
                                    <a href="javascript:void(0)" 
                                       @click.prevent="handleProjetButtonClick(s)" 
                                       style="color:#1a73e8; font-size:13px; text-decoration:none; cursor:pointer; font-weight:500;"
                                       :title="getSelectedProjetForStagiaire(s)?.objet || 'Cliquer pour choisir un projet'">
                                        {{ getSelectedProjetForStagiaire(s)?.titre ? truncateText(getSelectedProjetForStagiaire(s).titre, 20) : 'Choisir un projet' }}
                                    </a>
                                </td>
                                
                                <!-- Statut -->
                                <td style="padding:8px; vertical-align:middle;">
                                    <div style="display:flex; flex-direction:column; gap:3px;">
                                        <span v-if="getSelectedProjetForStagiaire(s)" class="badge bg-success" style="font-size:11px; padding:3px 8px;">
                                            <i class="fas fa-check-circle"></i> Projet
                                        </span>
                                        <span v-else class="badge bg-danger" style="font-size:11px; padding:3px 8px;">
                                            <i class="fas fa-times-circle"></i> Sans projet
                                        </span>
                                        <span v-if="hasAnyRapportForStagiaire(s.id)" class="badge bg-primary" style="font-size:11px; padding:3px 8px;">
                                            <i class="fas fa-file-pdf"></i> Rapport
                                        </span>
                                        <span v-else class="badge bg-secondary" style="font-size:11px; padding:3px 8px;">
                                            <i class="fas fa-file"></i> Aucun
                                        </span>
                                    </div>
                                </td>
                                
                                <!-- Rapports : V0, V1, V2 cliquables -->
                                <td style="padding:8px; vertical-align:middle;">
                                    <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                                        <!-- Version 0 -->
                                        <div style="display:flex; align-items:center; gap:3px;">
                                            <a v-if="getRapportPdfPath(s.id, 0)" 
                                               href="javascript:void(0)" 
                                               @click="viewRapport(s.id, 0)" 
                                               style="cursor:pointer; font-size:14px; font-weight:600; color:#1a73e8; background:#dbeafe; padding:4px 10px; border-radius:4px; border:1px solid #93c5fd; text-decoration:none; display:inline-flex; align-items:center; gap:4px; transition:all 0.2s;"
                                               @mouseenter="this.style.background='#bfdbfe'"
                                               @mouseleave="this.style.background='#dbeafe'"
                                               title="Voir la version 0 du rapport">
                                                <i class="fas fa-file-pdf" style="font-size:12px;"></i> V0
                                            </a>
                                            <span v-else style="font-size:13px; color:#adb5bd; background:#f1f3f5; padding:4px 10px; border-radius:4px; border:1px dashed #d1d5db;">
                                                <i class="fas fa-times" style="font-size:11px; margin-right:3px;"></i> V0
                                            </span>
                                        </div>
                                        
                                        <!-- Version 1 -->
                                        <div style="display:flex; align-items:center; gap:3px;">
                                            <a v-if="getRapportPdfPath(s.id, 1)" 
                                               href="javascript:void(0)" 
                                               @click="viewRapport(s.id, 1)" 
                                               style="cursor:pointer; font-size:14px; font-weight:600; color:#065f46; background:#d1fae5; padding:4px 10px; border-radius:4px; border:1px solid #6ee7b7; text-decoration:none; display:inline-flex; align-items:center; gap:4px; transition:all 0.2s;"
                                               @mouseenter="this.style.background='#a7f3d0'"
                                               @mouseleave="this.style.background='#d1fae5'"
                                               title="Voir la version 1 du rapport">
                                                <i class="fas fa-file-pdf" style="font-size:12px;"></i> V1
                                            </a>
                                            <span v-else style="font-size:13px; color:#adb5bd; background:#f1f3f5; padding:4px 10px; border-radius:4px; border:1px dashed #d1d5db;">
                                                <i class="fas fa-times" style="font-size:11px; margin-right:3px;"></i> V1
                                            </span>
                                        </div>
                                        
                                        <!-- Version 2 -->
                                        <div style="display:flex; align-items:center; gap:3px;">
                                            <a v-if="getRapportPdfPath(s.id, 2)" 
                                               href="javascript:void(0)" 
                                               @click="viewRapport(s.id, 2)" 
                                               style="cursor:pointer; font-size:14px; font-weight:600; color:#92400e; background:#fef3c7; padding:4px 10px; border-radius:4px; border:1px solid #fcd34d; text-decoration:none; display:inline-flex; align-items:center; gap:4px; transition:all 0.2s;"
                                               @mouseenter="this.style.background='#fde68a'"
                                               @mouseleave="this.style.background='#fef3c7'"
                                               title="Voir la version 2 du rapport">
                                                <i class="fas fa-file-pdf" style="font-size:12px;"></i> V2
                                            </a>
                                            <span v-else style="font-size:13px; color:#adb5bd; background:#f1f3f5; padding:4px 10px; border-radius:4px; border:1px dashed #d1d5db;">
                                                <i class="fas fa-times" style="font-size:11px; margin-right:3px;"></i> V2
                                            </span>
                                        </div>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>

    <!-- Section des remarques (conversation) -->
    <div class="text-danger" v-if="rapportError" style="font-size:14px; margin-top:10px;">
        {{ rapportError }}
    </div>

    <div v-if="rapportView" style="margin-top:15px; padding:15px; background:#f8f9fa; border-radius:8px; border:1px solid #e9ecef;">
        <div v-if="rapportView.versions && rapportView.versions.length" class="mb-3">
            <label style="font-size:14px; font-weight:600; display:block; margin-bottom:6px;">
                <i class="fas fa-code-branch"></i> Versions disponibles :
            </label>
            <div style="display:flex; flex-wrap:wrap; gap:5px;">
                <button v-for="v in rapportView.versions" :key="v.id" 
                        class="btn btn-sm" 
                        :style="{
                            background: v.version === rapportView.version ? '#ED1C24' : '#f8f9fa',
                            color: v.version === rapportView.version ? 'white' : '#1a1a1a',
                            border: v.version === rapportView.version ? '1px solid #ED1C24' : '1px solid #dee2e6',
                            padding: '6px 14px',
                            fontSize: '13px'
                        }"
                        @click="viewRapport(rapportView.stagiaire_id, v.version)">
                    Version {{ v.version }}
                </button>
            </div>
        </div>
        
        <div v-if="rapportView.pdf_path" style="margin-top:10px;">
            <p style="font-size:14px; margin-bottom:4px;">
                <strong>{{ rapportView.titre || 'Rapport sans titre' }}</strong>
            </p>
            <a :href="'/pdfs/'+rapportView.pdf_path" target="_blank" class="btn btn-primary" style="font-size:13px; padding:6px 16px;">
                <i class="fas fa-file-pdf"></i> Télécharger le PDF
            </a>
        </div>

        <div class="rapport-remarques mt-3">
            <h6 style="font-size:14px; font-weight:600; margin-bottom:8px;">
                <i class="fas fa-comments"></i> Conversation
            </h6>
            <div v-if="(rapportView.versions.find(v => v.version === rapportView.version)?.remarques || []).length">
                <div v-for="r in (rapportView.versions.find(v => v.version === rapportView.version)?.remarques || [])" :key="r.id" 
                     style="background:white; padding:8px 12px; border-radius:6px; margin-bottom:6px; border:1px solid #e9ecef;">
                    <div style="display:flex; justify-content:space-between; font-size:12px; color:#6c757d;">
                        <span style="font-weight:600; color:#1a1a1a;">
                            {{ r.auteur_username || (r.auteur_role === 'stagiaire' ? 'Stagiaire' : 'Encadrant') }}
                        </span>
                        <span v-if="r.date_remarque">{{ new Date(r.date_remarque).toLocaleString('fr-FR') }}</span>
                    </div>
                    <div style="font-size:14px; margin-top:4px;">{{ r.contenu }}</div>
                </div>
            </div>
            <div v-else class="text-muted" style="font-size:14px;">Aucun message pour cette version.</div>
        </div>

        <div class="mt-3">
            <h6 style="font-size:14px; font-weight:600; margin-bottom:6px;">
                <i class="fas fa-plus-circle"></i> Ajouter un message
            </h6>
            <textarea v-model="remarqueText" rows="3" class="form-control" style="font-size:14px; padding:8px 12px;" placeholder="Écrire un message..."></textarea>
            <button class="btn btn-danger mt-2" @click="addRemarque(rapportView.stagiaire_id)" style="font-size:14px; padding:8px 20px;">
                <i class="fas fa-paper-plane"></i> Envoyer
            </button>
        </div>
    </div>

    <!-- Project Modal -->
    <div v-if="showProjetModal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="projetModalTitle">
        <div class="modal-content" style="max-width: 560px;">
            <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #e2e8f0; padding-bottom: 12px; margin-bottom: 16px;">
                <h3 id="projetModalTitle" style="margin: 0; font-size: 18px; font-weight: 700; color: #1e293b; display: flex; align-items: center; gap: 8px;">
                    <i :class="projetModalMode === 'create' ? 'fas fa-folder-plus' : 'fas fa-edit'" style="color: #ED1C24;"></i>
                    <span v-if="projetModalMode === 'create'">Créer un nouveau projet</span>
                    <span v-else>Modifier le projet</span>
                </h3>
                <button type="button" @click="closeProjetModal" style="background: none; border: none; font-size: 18px; color: #64748b; cursor: pointer; padding: 4px;" title="Fermer" aria-label="Fermer la boîte de dialogue">
                    <i class="fas fa-times"></i>
                </button>
            </div>

            <div v-if="projetError" class="alert alert-danger" style="margin-bottom: 14px; font-size: 13px; padding: 10px 14px;">
                <i class="fas fa-exclamation-circle" style="margin-right: 6px;"></i> {{ projetError }}
            </div>
            <div v-if="projetSuccess" class="alert alert-success" style="margin-bottom: 14px; font-size: 13px; padding: 10px 14px;">
                <i class="fas fa-check-circle" style="margin-right: 6px;"></i> {{ projetSuccess }}
            </div>

            <form @submit.prevent="saveProjet">
                <div class="form-group" style="margin-bottom: 14px;">
                    <label for="projet-type" style="font-weight: 600; font-size: 13px; margin-bottom: 4px; display: block; color: #334155;">
                        Type de projet <span style="color: #ED1C24;">*</span>
                    </label>
                    <select id="projet-type" v-model="projetForm.type" class="form-control" required style="font-size: 14px;">
                        <option value="">Sélectionnez un type de stage</option>
                        <option value="PFE">PFE (Projet de Fin d'Études)</option>
                        <option value="été">Stage d'été (Immersion / Perfectionnement)</option>
                        <option value="technicien">Stage Technicien</option>
                    </select>
                </div>

                <div class="form-group" style="margin-bottom: 14px;">
                    <label for="projet-titre" style="font-weight: 600; font-size: 13px; margin-bottom: 4px; display: block; color: #334155;">
                        Titre du projet <span style="color: #ED1C24;">*</span>
                    </label>
                    <input id="projet-titre" v-model="projetForm.titre" type="text" class="form-control" required placeholder="Ex. Développement d'une plateforme..." style="font-size: 14px;">
                </div>

                <div class="form-group" style="margin-bottom: 14px;">
                    <label for="projet-outils" style="font-weight: 600; font-size: 13px; margin-bottom: 4px; display: block; color: #334155;">
                        Technologies &amp; outils recommandés <span style="color: #ED1C24;">*</span>
                    </label>
                    <input id="projet-outils" v-model="projetForm.outils" type="text" class="form-control" required placeholder="Ex. Python, Flask, Vue.js, PostgreSQL (séparés par des virgules)" style="font-size: 14px;">
                    <small class="text-muted" style="font-size: 11px; margin-top: 3px; display: block;">Séparez les technologies par des virgules pour un affichage en badges.</small>
                </div>

                <div class="form-group" style="margin-bottom: 16px;">
                    <label for="projet-objet" style="font-weight: 600; font-size: 13px; margin-bottom: 4px; display: block; color: #334155;">
                        Description / Objet du stage <span style="color: #ED1C24;">*</span>
                    </label>
                    <textarea id="projet-objet" v-model="projetForm.objet" class="form-control" rows="4" required placeholder="Décrivez les objectifs, le contexte et les livrables attendus..." style="font-size: 14px;"></textarea>
                </div>

                <!-- Info box for trainees currently assigned when in edit mode -->
                <div v-if="projetModalMode === 'edit'" class="modal-summary-box" style="margin-bottom: 16px;">
                    <div class="modal-summary-title">
                        <i class="fas fa-user-graduate" style="color: #ED1C24;"></i>
                        Stagiaires actuellement affectés ({{ getStagiairesAffectesPourProjet(projetForm.id).length }})
                    </div>
                    <div v-if="getStagiairesAffectesPourProjet(projetForm.id).length" class="projet-stagiaires-container" style="margin-top: 6px;">
                        <span v-for="s in getStagiairesAffectesPourProjet(projetForm.id)" :key="'modal-edit-st-' + s.id" class="projet-trainee-pill">
                            <i class="fas fa-user-graduate" style="font-size: 10px;"></i>
                            {{ s.username }} ({{ s.email }})
                        </span>
                    </div>
                    <div v-else class="modal-summary-meta">
                        Aucun stagiaire affecté à ce projet actuellement.
                    </div>
                </div>

                <div style="display: flex; gap: 10px; justify-content: flex-end; align-items: center; border-top: 1px solid #f1f5f9; padding-top: 14px; flex-wrap: wrap;">
                    <button v-if="projetModalMode === 'edit'" type="button" @click="deleteProjet(projetForm.id)" class="btn btn-outline-danger" :disabled="projetDeleting" style="margin-right: auto; padding: 8px 14px; font-size: 13px;">
                        <i class="fas fa-trash"></i> {{ projetDeleting ? 'Suppression...' : 'Supprimer' }}
                    </button>
                    <button type="button" @click="closeProjetModal" class="btn btn-secondary" :disabled="projetSaving" style="padding: 8px 16px; font-size: 13px;">
                        <i class="fas fa-times"></i> Annuler
                    </button>
                    <button type="submit" class="btn btn-primary" :disabled="projetSaving" style="padding: 8px 18px; font-size: 13px;">
                        <i v-if="projetSaving" class="fas fa-spinner fa-spin"></i>
                        <i v-else class="fas fa-save"></i>
                        {{ projetSaving ? 'Enregistrement...' : (projetModalMode === 'create' ? 'Créer le projet' : 'Enregistrer les modifications') }}
                    </button>
                </div>
            </form>
        </div>
    </div>

    <!-- Affectation Modal -->
    <div v-if="showAffectationModal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="affectationModalTitle">
        <div class="modal-content" style="max-width: 520px;">
            <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #e2e8f0; padding-bottom: 12px; margin-bottom: 16px;">
                <h3 id="affectationModalTitle" style="margin: 0; font-size: 18px; font-weight: 700; color: #1e293b; display: flex; align-items: center; gap: 8px;">
                    <i :class="affectationModalMode === 'assign' ? 'fas fa-user-plus' : 'fas fa-user-minus'" style="color: #ED1C24;"></i>
                    <span>{{ affectationModalMode === 'assign' ? 'Affecter un stagiaire au sujet' : 'Désaffecter un stagiaire du sujet' }}</span>
                </h3>
                <button type="button" @click="closeAffectationModal" style="background: none; border: none; font-size: 18px; color: #64748b; cursor: pointer; padding: 4px;" title="Fermer" aria-label="Fermer la boîte de dialogue">
                    <i class="fas fa-times"></i>
                </button>
            </div>

            <!-- Résumé du projet cible -->
            <div class="modal-summary-box" style="margin-bottom: 14px;">
                <div class="modal-summary-title">
                    <i class="fas fa-folder-open" style="color: #ED1C24;"></i>
                    {{ getProjetTitreById(sujetAffectForm.projet_id) || 'Projet sélectionné' }}
                </div>
                <div class="modal-summary-meta" v-if="sujetAffectForm.projet_id">
                    Identifiant du projet : #{{ sujetAffectForm.projet_id }}
                </div>
            </div>

            <div v-if="sujetAffectError" class="alert alert-danger" style="margin-bottom: 14px; font-size: 13px; padding: 10px 14px;">
                <i class="fas fa-exclamation-circle" style="margin-right: 6px;"></i> {{ sujetAffectError }}
            </div>
            <div v-if="sujetAffectSuccess" class="alert alert-success" style="margin-bottom: 14px; font-size: 13px; padding: 10px 14px;">
                <i class="fas fa-check-circle" style="margin-right: 6px;"></i> {{ sujetAffectSuccess }}
            </div>

            <!-- Mode Affectation -->
            <div class="form-group" v-if="affectationModalMode === 'assign'">
                <label for="affectation-stagiaire-select" style="font-weight: 600; font-size: 13px; margin-bottom: 4px; display: block; color: #334155;">
                    Choisir un stagiaire disponible
                </label>
                <select id="affectation-stagiaire-select" v-model="sujetAffectForm.stagiaire_id" class="form-control" style="font-size: 14px;">
                    <option value="">-- Sélectionner un stagiaire disponible --</option>
                    <option v-for="s in stagiairesDisponiblesPourAffectation" :key="'modal-st-' + s.id" :value="s.id">
                        {{ s.username }} ({{ s.email }})
                    </option>
                </select>

                <div v-if="getStagiairesForSelectedProjet().length" class="modal-summary-box" style="margin-top: 12px;">
                    <div style="font-size: 12px; font-weight: 600; color: #475569; margin-bottom: 4px;">
                        <i class="fas fa-users" style="color: #0284c7;"></i> Déjà affecté(s) à ce projet :
                    </div>
                    <div class="projet-stagiaires-container">
                        <span v-for="s in getStagiairesForSelectedProjet()" :key="'modal-st-assigned-' + s.affectation_id" class="projet-trainee-pill">
                            <i class="fas fa-user-graduate" style="font-size: 10px;"></i>
                            {{ s.username }}
                        </span>
                    </div>
                </div>

                <div v-if="!stagiairesDisponiblesPourAffectation.length" class="alert alert-info" style="margin-top: 12px; font-size: 12px; padding: 10px;">
                    <i class="fas fa-info-circle"></i> Aucun stagiaire non affecté parmi vos stagiaires. Les stagiaires déjà affectés à un autre sujet ne sont pas sélectionnables.
                </div>
            </div>

            <!-- Mode Désaffectation -->
            <div class="form-group" v-else>
                <label for="desaffectation-stagiaire-select" style="font-weight: 600; font-size: 13px; margin-bottom: 4px; display: block; color: #334155;">
                    Choisir le stagiaire à désaffecter
                </label>
                <select id="desaffectation-stagiaire-select" v-model="sujetAffectForm.affectation_id" class="form-control" style="font-size: 14px;">
                    <option value="">-- Sélectionner un stagiaire --</option>
                    <option v-for="s in getStagiairesForSelectedProjet()" :key="'modal-aff-' + s.affectation_id" :value="s.affectation_id">
                        {{ s.username }} ({{ s.email }})
                    </option>
                </select>

                <div v-if="!getStagiairesForSelectedProjet().length" class="alert alert-warning" style="margin-top: 12px; font-size: 12px; padding: 10px;">
                    <i class="fas fa-exclamation-triangle"></i> Aucun stagiaire n'est actuellement affecté à ce projet.
                </div>
                <div v-else class="text-muted" style="margin-top: 8px; font-size: 12px;">
                    <i class="fas fa-shield-alt"></i> La désaffectation libère le stagiaire et lui permet de recevoir un autre sujet de stage.
                </div>
            </div>

            <div style="display: flex; gap: 10px; justify-content: flex-end; align-items: center; border-top: 1px solid #f1f5f9; padding-top: 14px; margin-top: 16px;">
                <button type="button" class="btn btn-secondary" @click="closeAffectationModal" :disabled="sujetAffectLoading" style="padding: 8px 16px; font-size: 13px;">
                    <i class="fas fa-times"></i> Fermer
                </button>
                <button v-if="affectationModalMode === 'assign'" class="btn btn-primary" @click="enregistrerAffectationDepuisModal" :disabled="!sujetAffectForm.stagiaire_id || sujetAffectLoading" style="padding: 8px 18px; font-size: 13px;">
                    <i v-if="sujetAffectLoading" class="fas fa-spinner fa-spin"></i>
                    <i v-else class="fas fa-check"></i>
                    {{ sujetAffectLoading ? 'Affectation en cours...' : "Confirmer l'affectation" }}
                </button>
                <button v-else class="btn btn-danger" @click="enregistrerDesaffectationDepuisModal" :disabled="!sujetAffectForm.affectation_id || sujetAffectLoading" style="padding: 8px 18px; font-size: 13px;">
                    <i v-if="sujetAffectLoading" class="fas fa-spinner fa-spin"></i>
                    <i v-else class="fas fa-unlink"></i>
                    {{ sujetAffectLoading ? 'Désaffectation en cours...' : 'Confirmer la désaffectation' }}
                </button>
            </div>
        </div>
    </div>

    <!-- Projet Picker Modal -->
    <div v-if="showProjetPickerModal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="projetPickerModalTitle">
        <div class="modal-content" style="max-width: 500px;">
            <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #e2e8f0; padding-bottom: 12px; margin-bottom: 14px;">
                <h3 id="projetPickerModalTitle" style="margin: 0; font-size: 18px; font-weight: 700; color: #1e293b; display: flex; align-items: center; gap: 8px;">
                    <i class="fas fa-folder-open" style="color: #ED1C24;"></i>
                    <span>Choisir un projet pour le stagiaire</span>
                </h3>
                <button type="button" @click="closeProjetPickerModal" style="background: none; border: none; font-size: 18px; color: #64748b; cursor: pointer; padding: 4px;" title="Fermer" aria-label="Fermer la boîte de dialogue">
                    <i class="fas fa-times"></i>
                </button>
            </div>

            <div class="modal-summary-box" style="margin-bottom: 14px;">
                <div class="modal-summary-title">
                    <i class="fas fa-user-graduate" style="color: #ED1C24;"></i>
                    Stagiaire : {{ projetPickerStagiaire?.username || '-' }}
                </div>
                <div class="modal-summary-meta" v-if="projetPickerStagiaire?.email">
                    {{ projetPickerStagiaire.email }} — Type de stage : {{ projetPickerStagiaire.type_stage || 'Non défini' }}
                </div>
            </div>

            <div v-if="projets.length === 0" class="empty-state" style="padding: 20px;">
                <i class="fas fa-folder-open empty-state-icon" style="font-size: 28px; color: #94a3b8;"></i>
                <div class="empty-state-title" style="font-size: 14px;">Aucun projet disponible</div>
                <div class="empty-state-sub" style="font-size: 12px;">Créez d'abord un sujet de stage dans la section « Projets et affectations ».</div>
            </div>
            <div v-else style="display: flex; flex-direction: column; gap: 8px; max-height: 320px; overflow-y: auto; padding-right: 4px;">
                <button v-for="p in projets" :key="'picker-' + p.id" 
                        class="btn btn-outline-primary" 
                        style="text-align: left; display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; font-size: 13px; border-radius: 6px;"
                        @click="chooseProjetForStagiaire(p.id)">
                    <span style="display: flex; align-items: center; gap: 8px;">
                        <i class="fas fa-folder" style="color: #ED1C24;"></i>
                        <strong>{{ p.titre }}</strong>
                    </span>
                    <span class="badge" :class="getProjetTypeBadgeClass(p.type)" style="font-size: 11px;">{{ p.type || 'PFE' }}</span>
                </button>
            </div>

            <div style="display: flex; justify-content: flex-end; margin-top: 16px; border-top: 1px solid #f1f5f9; padding-top: 12px;">
                <button @click="closeProjetPickerModal" class="btn btn-secondary" style="padding: 8px 16px; font-size: 13px;">
                    <i class="fas fa-times"></i> Fermer
                </button>
            </div>
        </div>
    </div>
</div>
           <!-- ============================================================ -->
<!-- STAGIAIRE DASHBOARD -->
<!-- ============================================================ -->
<div v-else-if="activeSection !== 'mon-profil' && user.role === 'stagiaire'" class="stagiaire-dashboard">

    <!-- En-tête de bienvenue -->
    <div v-if="activeSection === 'dashboard'" id="dashboard" class="dash-welcome dash-welcome--stagiaire">
        <div class="dash-welcome-left">
            <div class="dash-welcome-icon"><i class="fas fa-user-graduate"></i></div>
            <div>
                <div class="dash-welcome-title">Bonjour, {{ user.username }} 👋</div>
                <div class="dash-welcome-sub">Tableau de bord Stagiaire — Suivez vos rapports, attestations et projets</div>
            </div>
        </div>
    </div>

    <div v-if="activeSection === 'dashboard'" class="stagiaire-overview" aria-label="Résumé rapide de votre stage">
        <button type="button" class="stagiaire-overview-card" @click="navigateTo('mon-projet')">
            <span class="stagiaire-overview-icon"><i class="fas fa-project-diagram"></i></span>
            <span>
                <small>Mon projet</small>
                <strong>{{ monProjet && monProjet.projet ? monProjet.projet.titre : 'Non affecté' }}</strong>
            </span>
            <i class="fas fa-chevron-right stagiaire-overview-arrow"></i>
        </button>
        <button type="button" class="stagiaire-overview-card" @click="navigateTo('rapport')">
            <span class="stagiaire-overview-icon"><i class="fas fa-file-alt"></i></span>
            <span>
                <small>Rapports</small>
                <strong>{{ myRapport && myRapport.versions ? (myRapport.versions.length + ' / 3 déposés') : 'Aucun rapport' }}</strong>
            </span>
            <i class="fas fa-chevron-right stagiaire-overview-arrow"></i>
        </button>
        <button type="button" class="stagiaire-overview-card" @click="navigateTo('attestations')">
            <span class="stagiaire-overview-icon"><i class="fas fa-certificate"></i></span>
            <span>
                <small>Attestations</small>
                <strong>{{ attestationsStage && attestationsStage.length ? attestationsStage.length + ' demande(s)' : 'Nouvelle demande' }}</strong>
            </span>
            <i class="fas fa-chevron-right stagiaire-overview-arrow"></i>
        </button>
        <button type="button" class="stagiaire-overview-card" @click="navigateTo('dossier')">
            <span class="stagiaire-overview-icon"><i class="fas fa-folder-open"></i></span>
            <span>
                <small>Dossier numérique</small>
                <strong>{{ pdfFile ? pdfFile.name : 'PDF à téléverser' }}</strong>
            </span>
            <i class="fas fa-chevron-right stagiaire-overview-arrow"></i>
        </button>
    </div>

    <section v-if="activeSection === 'dashboard'" class="stagiaire-progress card" aria-labelledby="stagiaire-progress-title">
        <div class="stagiaire-progress-header">
            <div>
                <span class="stagiaire-progress-eyebrow">Votre parcours</span>
                <h3 id="stagiaire-progress-title">Progression du stage</h3>
            </div>
            <span class="stagiaire-progress-percent">{{ stagiaireProgress.percentage }}%</span>
        </div>
        <div class="stagiaire-progress-track" role="progressbar"
             aria-label="Progression du stage"
             :aria-valuenow="stagiaireProgress.percentage"
             aria-valuemin="0"
             aria-valuemax="100">
            <span :style="{ width: stagiaireProgress.percentage + '%' }"></span>
        </div>
        <div class="stagiaire-progress-summary">
            {{ stagiaireProgress.completedCount }} sur {{ stagiaireProgress.steps.length }} étapes terminées
        </div>
        <div class="stagiaire-progress-list">
            <button v-for="step in stagiaireProgress.steps" :key="step.key"
                    type="button"
                    class="stagiaire-progress-step"
                    :class="{ 'is-complete': step.completed }"
                    @click="navigateTo(step.section)">
                <span class="stagiaire-progress-icon"><i :class="['fas', step.completed ? 'fa-check' : step.icon]"></i></span>
                <span class="stagiaire-progress-label">{{ step.label }}</span>
                <span class="stagiaire-progress-status">{{ step.completed ? 'Terminé' : 'À faire' }}</span>
            </button>
        </div>
    </section>

    <!-- Attestation de stage -->
    <div v-if="activeSection === 'attestations'" id="attestations" class="card">
        <h3 class="card-header"><i class="fas fa-certificate"></i> Attestation de stage</h3>
        <div class="card-body">
            <form @submit.prevent="envoyerAttestationStage">
                <!-- Prénom et Nom -->
                <div class="row">
                    <div class="col-md-6">
                        <div class="form-group">
                            <label>Prénom <span style="color:red;">*</span></label>
                            <input v-model="attestationForm.prenom" type="text" class="form-control" placeholder="Votre prénom" required>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="form-group">
                            <label>Nom <span style="color:red;">*</span></label>
                            <input v-model="attestationForm.nom" type="text" class="form-control" placeholder="Votre nom" required>
                        </div>
                    </div>
                </div>

                <div class="row">
                    <div class="col-md-12">
                        <div class="form-group">
                            <label>Établissement d'accueil du stage <span style="color:red;">*</span></label>
                            <input v-model="attestationForm.organisation" type="text" class="form-control" placeholder="Ex: Société d'accueil, Nom de l'entreprise ou organisme..." required maxlength="255">
                            <small class="text-muted">Indiquez l'organisme ou l'établissement dans lequel vous effectuez votre stage.</small>
                        </div>
                    </div>
                </div>

                <div class="row mt-2">
                    <div class="col-md-12">
                        <div class="form-group">
                            <label>Sujet du stage <span style="color:red;">*</span></label>
                            <input v-model="attestationForm.sujet" type="text" class="form-control" placeholder="Ex: Conception et développement d'une application..." required maxlength="255">
                        </div>
                    </div>
                </div>

                <div class="row">
                    <div class="col-md-6">
                        <div class="form-group">
                            <label>Type de stage</label>
                            <select v-model="attestationForm.type_stage" class="form-control" required>
                                <option value="">Sélectionner</option>
                                <option value="Stage été">Stage été</option>
                                <option value="PFE">PFE</option>
                                <option value="Stage technicien">Stage technicien</option>
                            </select>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="form-group">
                            <label>Numéro CIN</label>
                            <input v-model="attestationForm.cin" type="text" class="form-control" placeholder="Ex: 12345678" required maxlength="8">
                            <small class="text-muted">8 chiffres exactement</small>
                        </div>
                    </div>
                </div>

                <div class="row mt-2">
                    <div class="col-md-6">
                        <div class="form-group">
                            <label>Date début</label>
                            <input v-model="attestationForm.date_debut" type="date" class="form-control" required>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="form-group">
                            <label>Date fin</label>
                            <input v-model="attestationForm.date_fin" type="date" class="form-control" required>
                        </div>
                    </div>
                </div>
                
                <div class="mt-3 d-flex gap-2">
                    <button class="btn btn-primary" type="submit">Soumettre la demande</button>
                    <button class="btn btn-secondary" type="button" @click="resetAttestationForm">Réinitialiser</button>
                </div>
            </form>
            <div v-if="attestationError" class="error mt-2">{{ attestationError }}</div>
            <div v-if="attestationSuccess" class="success mt-2">{{ attestationSuccess }}</div>
        </div>
    </div>

    <!-- Mes demandes d'attestation -->
    <div v-if="activeSection === 'attestations'" class="card">
        <h3 class="card-header"><i class="fas fa-list"></i> Mes demandes d'attestation</h3>
        <div class="card-body">
            <div class="table-responsive">
                <table class="table">
                    <thead>
                        <tr>
                            <th>Stagiaire</th>
                            <th>Période</th>
                            <th>Statut</th>
                            <th>Commentaire RH</th>
                            <th>Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr v-for="a in attestationsStage" :key="a.id">
                            <td>
                                <strong>{{ a.stagiaire_prenom || '' }} {{ a.stagiaire_nom || '' }}</strong>
                                <br><small style="color:#6c757d;">{{ a.organisation || '' }}<span v-if="a.sujet"> — {{ a.sujet }}</span></small>
                            </td>
                            <td>{{ a.date_debut }} → {{ a.date_fin }}</td>
                            <td>
                                <span v-if="a.statut === 'en attente'" class="badge bg-warning">En attente</span>
                                <span v-else-if="a.statut === 'émise' || a.statut === 'traitée'" class="badge bg-success">Émise</span>
                                <span v-else class="badge bg-danger">Refusée</span>
                            </td>
                            <td>{{ a.commentaire_rh || '-' }}</td>
                            <td>
                                <button v-if="a.statut === 'émise' || a.statut === 'traitée'" class="btn btn-outline-secondary btn-sm me-1" title="PDF" @click="telechargerAttestationPDF(a.id)">
                                    <i class="fas fa-file-pdf"></i>
                                </button>
                                <button v-if="a.statut === 'en attente'" class="btn btn-outline-danger btn-sm" title="Supprimer" @click="supprimerAttestation(a.id)">
                                    <i class="fas fa-trash"></i>
                                </button>
                            </td>
                        </tr>
                        <tr v-if="attestationsStage.length === 0">
                            <td colspan="5" class="text-center">Aucune demande</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- Mon Projet -->
    <div v-if="activeSection === 'mon-projet'" id="mon-projet" class="card">
        <h3 class="card-header">
            <i class="fas fa-project-diagram"></i>
            Mon Projet
        </h3>
        <div class="card-body">
            <div v-if="projetLoading" class="text-center">
                <i class="fas fa-spinner fa-spin"></i> Chargement...
            </div>
            <div v-else-if="monProjet && monProjet.projet">
                <div class="project-details">
                    <div class="project-info-grid">
                        <!-- Informations du projet -->
                        <div class="info-group">
                            <label>Titre du projet</label>
                            <p class="info-value"><strong>{{ monProjet.projet.titre }}</strong></p>
                        </div>
                        <div class="info-group">
                            <label>Type de projet</label>
                            <p><span class="badge bg-primary">{{ monProjet.projet.type }}</span></p>
                        </div>
                        <div class="info-group">
                            <label>Description</label>
                            <p class="info-value">{{ monProjet.projet.objet }}</p>
                        </div>
                        <div class="info-group">
                            <label>Outils utilisés</label>
                            <p class="info-value">{{ monProjet.projet.outils }}</p>
                        </div>
                    </div>

                    <!-- Section Encadrant -->
                    <div class="encadrant-section">
                        <h4 class="encadrant-title">
                            <i class="fas fa-chalkboard-teacher"></i> Encadrant
                        </h4>
                        <div class="encadrant-info-grid">
                            <div class="info-group">
                                <label>Nom et Prénom</label>
                                <p class="info-value"><strong>{{ monProjet.encadrant_username || 'Non défini' }}</strong></p>
                            </div>
                            <div class="info-group">
                                <label>Département</label>
                                <p class="info-value">
                                    <span class="department-badge">{{ monProjet.encadrant_departement || 'Non défini' }}</span>
                                </p>
                            </div>
                            <div class="info-group">
                                <label>Fonction</label>
                                <p class="info-value">
                                    <span class="function-badge">{{ monProjet.encadrant_fonction || 'Non défini' }}</span>
                                </p>
                            </div>
                            <div class="info-group">
                                <label>Email</label>
                                <p class="info-value">
                                    <a v-if="monProjet.encadrant_email" 
                                       :href="'mailto:' + monProjet.encadrant_email"
                                       class="email-link">
                                        <i class="fas fa-envelope"></i> {{ monProjet.encadrant_email }}
                                    </a>
                                    <span v-else class="text-muted">Non défini</span>
                                </p>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            <div v-else class="text-center">
                <p>Aucun projet ne vous a été affecté pour le moment.</p>
                <p class="text-muted">Contactez votre encadrant ou le service RH.</p>
            </div>
        </div>
    </div>

    <!-- Mon Dossier Numérique -->
    <div v-if="activeSection === 'dossier'" id="dossier" class="card">
        <h3 class="card-header">
            <i class="fas fa-file-upload"></i>
            Mon Dossier Numérique
        </h3>
        <div class="card-body">
            <div class="form-group">
                <label for="pdf-file">Télécharger votre dossier PDF</label>
                <input 
                    id="pdf-file" 
                    type="file" 
                    @change="handlePdfChange" 
                    accept=".pdf"
                    class="form-control"
                >
            </div>
            <button class="btn btn-primary" @click="uploadPdf" :disabled="!pdfFile">
                <i class="fas fa-upload"></i> Soumettre
            </button>
            <div v-if="pdfUploadStatus" :class="pdfUploadStatus.includes('réussi') ? 'success' : 'error'" class="mt-3">
                {{ pdfUploadStatus }}
            </div>
        </div>
    </div>

    <!-- Rapports de stage -->
    <div v-if="activeSection === 'rapport'" id="rapport" class="card">
        <h3 class="card-header" style="display: flex; align-items: center; gap: 10px; text-align: left; justify-content: flex-start;">
            <i class="fas fa-file-alt" style="color: var(--oo-red);"></i>
            <span>Rapports de stage</span>
            <button class="btn btn-outline-secondary btn-sm" @click="fetchMyRapport()" style="margin-left:auto;" title="Rafraîchir les rapports">
                <i class="fas fa-rotate" :class="{ 'fa-spin': rapportLoading }"></i> Actualiser
            </button>
        </h3>
        <div class="card-body">
            <div v-if="user.role === 'stagiaire'">
                <!-- État de chargement initial -->
                <div v-if="rapportLoading && !myRapport" class="rapport-loading-state">
                    <i class="fas fa-spinner fa-spin"></i>
                    <span>Chargement de vos rapports de stage...</span>
                </div>

                <div v-else>
                    <!-- Barre de synthèse si un rapport existe -->
                    <div v-if="myRapport" class="rapport-summary-bar">
                        <div class="rapport-summary-item">
                            <i class="fas fa-folder-open text-primary"></i>
                            <span>Progression : <strong>{{ (myRapport.versions || []).length }} / 3 versions déposées</strong></span>
                        </div>
                        <div class="rapport-summary-item" v-if="myRapport.version !== undefined && myRapport.version !== null">
                            <i class="fas fa-eye" style="color: var(--oo-red);"></i>
                            <span>Version affichée : <strong>{{ getVersionLabel(myRapport.version) }}</strong></span>
                        </div>
                        <div class="rapport-summary-item">
                            <span v-if="allVersionsSubmitted" class="badge bg-success text-white">
                                <i class="fas fa-check-double"></i> Cycle complet
                            </span>
                            <span v-else class="badge bg-light text-dark">
                                <i class="fas fa-clock"></i> Prochaine version attendue : Version {{ nextAvailableVersion !== null ? nextAvailableVersion : '-' }}
                            </span>
                        </div>
                    </div>

                    <!-- Liste des versions déposées -->
                    <div v-if="myRapport && myRapport.versions && myRapport.versions.length" class="rapport-section">
                        <div class="rapport-grid">
                            <div v-for="v in myRapport.versions" :key="v.id" 
                                 class="rapport-version-card" 
                                 :class="{ 'is-selected': v.version === myRapport.version }">
                                <div class="rapport-version-header">
                                    <div>
                                        <div class="d-flex align-items-center gap-2 mb-1">
                                            <span class="rapport-badge" :class="getVersionBadgeClass(v.version)">
                                                <i class="fas fa-bookmark"></i> {{ getVersionLabel(v.version) }}
                                            </span>
                                            <span v-if="v.version === myRapport.version" class="rapport-active-tag">
                                                <i class="fas fa-check-circle"></i> Active
                                            </span>
                                        </div>
                                        <div class="rapport-version-meta">
                                            <i class="fas fa-calendar-alt"></i> Déposé le {{ formatRapportDate(v.date_depot) }}
                                        </div>
                                    </div>
                                    <div class="rapport-version-actions">
                                        <a v-if="v.pdf_path" 
                                           class="btn btn-sm btn-outline-primary" 
                                           :href="'/pdfs/' + v.pdf_path" 
                                           target="_blank" 
                                           title="Consulter le fichier PDF">
                                            <i class="fas fa-file-pdf"></i> Ouvrir le PDF
                                        </a>
                                        <button class="btn btn-sm" 
                                                :class="v.version === myRapport.version ? 'btn-secondary' : 'btn-outline-secondary'" 
                                                @click="fetchMyRapport(null, v.version)"
                                                :disabled="v.version === myRapport.version"
                                                :title="v.version === myRapport.version ? 'Cette version est déjà affichée' : 'Afficher les échanges de cette version'">
                                            <i class="fas fa-comments"></i> {{ v.version === myRapport.version ? 'Version affichée' : 'Voir échanges' }}
                                        </button>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <!-- Section Échanges & Remarques avec l'encadrant -->
                        <div class="rapport-exchange-section">
                            <div class="rapport-exchange-header">
                                <h6>
                                    <i class="fas fa-comments" style="color: var(--oo-red);"></i>
                                    <span>Échanges pédagogiques — Version {{ myRapport.version }}</span>
                                </h6>
                                <span class="badge bg-light text-muted">
                                    {{ activeVersionRemarques.length }} message(s)
                                </span>
                            </div>

                            <div v-if="activeVersionRemarques.length" class="rapport-thread-list">
                                <div v-for="r in activeVersionRemarques" :key="r.id" 
                                     class="remarque-bubble" 
                                     :class="r.auteur_role === 'stagiaire' ? 'remarque-bubble--stagiaire' : 'remarque-bubble--encadrant'">
                                    <div class="remarque-bubble-head">
                                        <span class="remarque-bubble-author">
                                            <i class="fas" :class="r.auteur_role === 'stagiaire' ? 'fa-user-graduate' : 'fa-chalkboard-teacher'"></i>
                                            {{ r.auteur_username || (r.auteur_role === 'stagiaire' ? 'Moi' : 'Encadrant') }}
                                        </span>
                                        <span class="remarque-bubble-date" v-if="r.date_remarque">
                                            {{ formatRapportDate(r.date_remarque) }}
                                        </span>
                                    </div>
                                    <div class="remarque-bubble-text">{{ r.contenu }}</div>
                                </div>
                            </div>
                            <div v-else class="rapport-empty-thread">
                                <i class="fas fa-comment-dots"></i>
                                <span>Aucune remarque enregistrée pour le moment sur la Version {{ myRapport.version }}. Vous pouvez poser une question ou envoyer une précision ci-dessous.</span>
                            </div>

                            <!-- Formulaire de réponse du stagiaire -->
                            <div class="rapport-remarque-form">
                                <label class="affect-field-label" for="stagiaire-remarque-input">
                                    <span>Écrire à votre encadrant (Version {{ myRapport.version }})</span>
                                </label>
                                <div class="mb-2">
                                    <textarea id="stagiaire-remarque-input" 
                                              v-model="remarqueTextStagiaire" 
                                              rows="2" 
                                              class="form-control" 
                                              placeholder="Écrire votre message ou poser une question à l'attention de votre encadrant..."></textarea>
                                </div>
                                <div class="d-flex justify-content-between align-items-center">
                                    <small class="affect-field-hint">
                                        <i class="fas fa-info-circle"></i> Le message sera rattaché à la Version {{ myRapport.version }}.
                                    </small>
                                    <button class="btn btn-outline-primary btn-sm" 
                                            @click="addRemarque(user.id, 'stagiaire')"
                                            :disabled="!remarqueTextStagiaire || !remarqueTextStagiaire.trim() || remarqueSubmitting">
                                        <i class="fas" :class="remarqueSubmitting ? 'fa-spinner fa-spin' : 'fa-paper-plane'"></i>
                                        <span>{{ remarqueSubmitting ? 'Envoi...' : 'Envoyer le message' }}</span>
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- État vide : aucun rapport déposé -->
                    <div v-else-if="!myRapport" class="rapport-empty-box">
                        <div class="rapport-empty-icon"><i class="fas fa-file-invoice"></i></div>
                        <h4>Aucun rapport de stage déposé pour le moment</h4>
                        <p>Vous n'avez pas encore soumis de livrable. Déposez votre première version (Version 0 — Initiale) à l'aide du formulaire ci-dessous pour démarrer le suivi avec votre encadrant.</p>
                    </div>

                    <!-- Zone de dépôt d'un rapport -->
                    <div class="rapport-upload-panel">
                        <div class="rapport-upload-header">
                            <h5>
                                <i class="fas fa-cloud-arrow-up"></i>
                                <span>{{ myRapport ? 'Déposer une nouvelle version du rapport' : 'Déposer votre rapport initial' }}</span>
                            </h5>
                            <p>Le cursus ESPRIT prévoit jusqu'à 3 versions (Version 0, 1 et 2). Chaque version déposée est définitive et accessible par votre encadrant pour évaluation et remarques.</p>
                        </div>

                        <!-- Si toutes les versions sont déjà soumises -->
                        <div v-if="allVersionsSubmitted" class="alert alert-info d-flex align-items-center gap-2 mb-0">
                            <i class="fas fa-info-circle"></i>
                            <div>
                                <strong>Cycle de dépôt complet :</strong> L'ensemble des 3 versions autorisées (0, 1 et 2) a déjà été soumis. Pour toute demande de révision exceptionnelle, contactez votre encadrant ou le Service des stages.
                            </div>
                        </div>

                        <!-- Formulaire de dépôt -->
                        <div v-else>
                            <div class="rapport-upload-grid">
                                <!-- Choix de la version -->
                                <div class="affect-field-group">
                                    <label class="affect-field-label" for="rapport-titre">
                                        <span>Version du document</span>
                                        <span class="affect-field-required">*</span>
                                    </label>
                                    <select id="rapport-titre" 
                                            v-model="rapportTitreOption" 
                                            class="form-select" 
                                            aria-label="Version du rapport">
                                        <option v-for="v in versionOptions" 
                                                :key="v" 
                                                :value="'Version ' + v" 
                                                :disabled="submittedVersions.has(v)">
                                            {{ getVersionLabel(v) }}{{ submittedVersions.has(v) ? ' (déjà soumise)' : '' }}
                                        </option>
                                    </select>
                                    <small v-if="isSelectedVersionAlreadySubmitted" class="affect-field-hint affect-field-hint--danger">
                                        <i class="fas fa-exclamation-triangle"></i> Cette version a déjà été soumise et ne peut pas être remplacée.
                                    </small>
                                    <small v-else class="affect-field-hint">
                                        <i class="fas fa-shield-alt"></i> Une version soumise ne peut plus être modifiée ultérieurement.
                                    </small>
                                </div>

                                <!-- Sélection du fichier PDF -->
                                <div class="affect-field-group">
                                    <label class="affect-field-label" for="rapport-file">
                                        <span>Fichier PDF du rapport</span>
                                        <span class="affect-field-required">*</span>
                                    </label>
                                    
                                    <!-- Input fichier natif (masqué si un fichier est déjà sélectionné) -->
                                    <input id="rapport-file" 
                                           type="file" 
                                           @change="handleRapportFileChange" 
                                           accept=".pdf" 
                                           class="form-control"
                                           :class="{ 'd-none': !!rapportFile }">
                                    
                                    <!-- Aperçu du fichier sélectionné -->
                                    <div v-if="rapportFile" class="rapport-selected-file">
                                        <i class="fas fa-file-pdf rapport-file-icon"></i>
                                        <div class="rapport-file-details">
                                            <span class="rapport-file-name" :title="rapportFile.name">{{ rapportFile.name }}</span>
                                            <span class="rapport-file-size">{{ formatFileSize(rapportFile.size) }}</span>
                                        </div>
                                        <button type="button" 
                                                class="btn btn-sm btn-outline-danger" 
                                                @click="clearRapportFile" 
                                                title="Retirer ce fichier">
                                            <i class="fas fa-times"></i> Retirer
                                        </button>
                                    </div>

                                    <small v-if="!rapportFile" class="affect-field-hint">
                                        <i class="fas fa-info-circle"></i> Format PDF uniquement (taille max recommandée : 20 Mo).
                                    </small>
                                    <small v-else class="affect-field-hint affect-field-hint--success">
                                        <i class="fas fa-check"></i> Fichier prêt pour le téléversement.
                                    </small>
                                </div>
                            </div>

                            <!-- Alertes retour utilisateur -->
                            <div v-if="rapportError" class="alert alert-danger d-flex align-items-center justify-content-between mb-3 py-2 px-3">
                                <div class="d-flex align-items-center gap-2">
                                    <i class="fas fa-circle-exclamation"></i>
                                    <span>{{ rapportError }}</span>
                                </div>
                                <button type="button" class="btn-close btn-sm" @click="rapportError = ''" aria-label="Fermer"></button>
                            </div>

                            <div v-if="rapportSuccess" class="alert alert-success d-flex align-items-center justify-content-between mb-3 py-2 px-3">
                                <div class="d-flex align-items-center gap-2">
                                    <i class="fas fa-circle-check"></i>
                                    <span>{{ rapportSuccess }}</span>
                                </div>
                                <button type="button" class="btn-close btn-sm" @click="rapportSuccess = ''" aria-label="Fermer"></button>
                            </div>

                            <!-- Bouton de soumission -->
                            <div class="d-flex justify-content-end">
                                <button class="btn btn-primary" 
                                        @click="submitRapport" 
                                        :disabled="!rapportFile || isSelectedVersionAlreadySubmitted || allVersionsSubmitted || rapportSubmitting">
                                    <i class="fas" :class="rapportSubmitting ? 'fa-spinner fa-spin' : 'fa-upload'"></i>
                                    <span>
                                        {{ rapportSubmitting 
                                            ? 'Dépôt en cours...' 
                                            : (selectedRapportVersionNumber !== null 
                                                ? ('Déposer la ' + getVersionLabel(selectedRapportVersionNumber)) 
                                                : 'Déposer le rapport') 
                                        }}
                                    </span>
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>
         

            <!-- ============================================================ -->
            <!-- CHATBOT SECTION (ESPRIT AI Assistant Refonte Premium) -->
            <!-- ============================================================ -->
            <div v-if="activeSection === 'chatbot'" id="chatbot" class="chatbot-card card chat-card">
                <!-- En-tête de l'Assistant -->
                <header class="chatbot-header">
                    <div class="chatbot-header-left">
                        <div class="chatbot-avatar-pulse">
                            <div class="chatbot-avatar-icon" aria-hidden="true">
                                <i class="fas fa-robot"></i>
                            </div>
                            <span class="chatbot-status-indicator" title="Service actif et prêt"></span>
                        </div>
                        <div class="chatbot-header-meta">
                            <div class="chatbot-header-title-row">
                                <h3 class="chatbot-title">Assistant Intelligent</h3>
                                <span class="chatbot-role-badge">
                                    <i class="fas fa-shield-alt"></i> ESPRIT AI
                                </span>
                            </div>
                            <p class="chatbot-subtitle">
                                <span v-if="user.role === 'stagiaire'">Votre assistant pour les démarches et rapports de stage</span>
                                <span v-else-if="user.role === 'encadrant'">Support encadrement académique et évaluations</span>
                                <span v-else-if="user.role === 'RH'">Portail d'assistance ressources humaines</span>
                                <span v-else>Assistance académique et administrative ESPRIT</span>
                            </p>
                        </div>
                    </div>

                    <div class="chatbot-header-actions">
                        <button 
                            type="button" 
                            class="chatbot-header-btn" 
                            @click="clearChat" 
                            title="Effacer la conversation et recommencer"
                            aria-label="Nouvelle conversation"
                        >
                            <i class="fas fa-redo-alt"></i>
                            <span class="chatbot-btn-text">Nouvelle conversation</span>
                        </button>
                        <button 
                            v-if="user.role === 'admin' || user.role === 'RH'" 
                            type="button" 
                            class="chatbot-header-btn" 
                            @click="fetchChatbotStats" 
                            title="Statistiques d'utilisation du chatbot"
                            aria-label="Voir les statistiques du chatbot"
                        >
                            <i class="fas fa-chart-bar"></i>
                            <span class="chatbot-btn-text">Statistiques</span>
                        </button>
                    </div>
                </header>

                <!-- Corps de la Conversation -->
                <div class="chatbot-body chat-messages" ref="chatMessagesContainer" tabindex="0" aria-label="Historique de la conversation" aria-live="polite">
                    <!-- État Vide : Accueil Intelligent -->
                    <div v-if="messages.length === 0" class="chatbot-empty-state">
                        <div class="chatbot-empty-icon" aria-hidden="true">
                            <i class="fas fa-graduation-cap"></i>
                        </div>
                        <h4 class="chatbot-empty-title">Bonjour {{ user.prenom || user.username }} !</h4>
                        <p class="chatbot-empty-desc">
                            Je suis l'assistant virtuel de la plateforme ESPRIT Stages. Posez-moi vos questions sur le déroulement, les conventions, le dépôt de rapport ou l'évaluation.
                        </p>
                        
                        <div v-if="initialSuggestions && initialSuggestions.length" class="chatbot-empty-suggestions">
                            <span class="chatbot-suggestions-heading">
                                <i class="fas fa-lightbulb"></i> Questions suggérées pour débuter :
                            </span>
                            <div class="chatbot-chips-wrap">
                                <button 
                                    v-for="(s, sIdx) in uniqueSuggestions(initialSuggestions).slice(0, 5)" 
                                    :key="'init-sugg-' + sIdx"
                                    type="button" 
                                    class="chatbot-suggestion-chip" 
                                    @click="handleSuggestionClick(s)"
                                >
                                    <i class="fas fa-arrow-right chatbot-chip-icon" aria-hidden="true"></i>
                                    <span>{{ s }}</span>
                                </button>
                            </div>
                        </div>
                    </div>

                    <!-- Flux de Messages -->
                    <div v-else class="chatbot-stream">
                        <div 
                            v-for="(message, mIndex) in messages" 
                            :key="message.id || mIndex"
                            :class="['chatbot-message-group', message.type === 'user' ? 'chatbot-message-group--user' : 'chatbot-message-group--bot']"
                        >
                            <!-- Avatar Assistant -->
                            <div v-if="message.type === 'bot'" class="chatbot-message-avatar" aria-hidden="true">
                                <i class="fas fa-robot"></i>
                            </div>

                            <!-- Contenu du Message -->
                            <div class="chatbot-bubble-wrap">
                                <div class="chatbot-bubble-author">
                                    <span class="chatbot-author-name">
                                        {{ message.type === 'user' ? 'Vous' : 'Assistant ESPRIT' }}
                                    </span>
                                    <span class="chatbot-message-time" v-if="message.time">
                                        {{ message.time }}
                                    </span>
                                </div>

                                <div :class="['chatbot-bubble', message.type === 'user' ? 'chatbot-bubble--user' : 'chatbot-bubble--bot']">
                                    <!-- RH: Liste d'employés trouvés -->
                                    <div v-if="message.type === 'bot' && message.meta && (message.meta.mode === 'rh-dept' || message.meta.mode === 'rh-multi-match') && message.meta.employees && message.meta.employees.length" class="chatbot-rh-card">
                                        <div class="chatbot-rh-header">
                                            <div class="chatbot-rh-title">
                                                <i class="fas fa-users"></i>
                                                <span v-if="message.meta.mode === 'rh-dept'">Employés — {{ message.meta.dept || 'Département' }}</span>
                                                <span v-else>Résultats — {{ message.meta.query_name || 'Recherche' }}</span>
                                            </div>
                                            <span class="chatbot-rh-count">
                                                {{ message.meta.match_count !== undefined ? message.meta.match_count : message.meta.employees.length }} trouvé(s)
                                            </span>
                                        </div>
                                        <div class="chatbot-rh-list">
                                            <div 
                                                v-for="e in message.meta.employees" 
                                                :key="e.email || e.full" 
                                                class="chatbot-rh-item" 
                                                @click="handleSuggestionClick(e.full)"
                                                title="Cliquer pour afficher les détails"
                                                role="button"
                                                tabindex="0"
                                            >
                                                <div class="chatbot-rh-item-main">
                                                    <span class="chatbot-rh-item-name">{{ e.full || 'Employé' }}</span>
                                                    <span v-if="e.position" class="chatbot-rh-item-pos">{{ e.position }}</span>
                                                </div>
                                                <div class="chatbot-rh-item-meta">
                                                    <span v-if="e.dept" class="chatbot-rh-item-dept"><i class="fas fa-building"></i> {{ e.dept }}</span>
                                                    <span v-if="e.email" class="chatbot-rh-item-email" @click.stop><i class="fas fa-envelope"></i> {{ e.email }}</span>
                                                </div>
                                            </div>
                                        </div>
                                    </div>

                                    <!-- RH: Départements disponibles -->
                                    <div v-else-if="message.type === 'bot' && message.meta && message.meta.mode === 'rh-dept-list' && message.meta.departments_preview && message.meta.departments_preview.length" class="chatbot-rh-card">
                                        <div class="chatbot-rh-header">
                                            <div class="chatbot-rh-title">
                                                <i class="fas fa-sitemap"></i> Départements disponibles
                                            </div>
                                            <span class="chatbot-rh-count">
                                                {{ message.meta.match_count !== undefined ? message.meta.match_count : message.meta.departments_preview.length }} département(s)
                                            </span>
                                        </div>
                                        <div class="chatbot-dept-grid">
                                            <button 
                                                v-for="d in message.meta.departments_preview" 
                                                :key="d" 
                                                type="button" 
                                                class="chatbot-dept-btn"
                                                @click="handleSuggestionClick(d)"
                                            >
                                                <i class="fas fa-folder"></i> {{ d }}
                                            </button>
                                        </div>
                                    </div>

                                    <!-- Message standard structuré en paragraphes et listes sécurisés -->
                                    <div v-else class="chatbot-text-content">
                                        <div v-for="(p, pIdx) in formatMessageParagraphs(message.text)" :key="pIdx" class="chatbot-paragraph">
                                            <div v-if="p.isList" class="chatbot-bullet-list">
                                                <div v-for="(item, iIdx) in p.items" :key="iIdx" class="chatbot-bullet-item">
                                                    <span class="chatbot-bullet-dot" aria-hidden="true"><i class="fas fa-check-circle"></i></span>
                                                    <span class="chatbot-bullet-text">{{ item }}</span>
                                                </div>
                                            </div>
                                            <p v-else class="chatbot-p">{{ p.text }}</p>
                                        </div>
                                    </div>
                                </div>

                                <!-- Pied de bulle : Feedback utilisateur & Diagnostic admin masqué -->
                                <div v-if="message.type === 'bot'" class="chatbot-bubble-footer">
                                    <div class="chatbot-feedback-wrap">
                                        <template v-if="!feedbackState[message.id]">
                                            <span class="chatbot-feedback-prompt">Cette réponse vous a-t-elle aidé ?</span>
                                            <button 
                                                type="button" 
                                                class="chatbot-feedback-btn chatbot-feedback-btn--up" 
                                                @click="sendFeedback(message, true)" 
                                                title="Réponse utile"
                                                aria-label="Réponse utile"
                                            >
                                                <i class="far fa-thumbs-up" aria-hidden="true"></i>
                                            </button>
                                            <button 
                                                type="button" 
                                                class="chatbot-feedback-btn chatbot-feedback-btn--down" 
                                                @click="sendFeedback(message, false)" 
                                                title="Réponse pas utile"
                                                aria-label="Réponse pas utile"
                                            >
                                                <i class="far fa-thumbs-down" aria-hidden="true"></i>
                                            </button>
                                        </template>
                                        <template v-else>
                                            <span v-if="feedbackState[message.id].error" class="chatbot-feedback-msg chatbot-feedback-msg--error">
                                                <i class="fas fa-exclamation-triangle" aria-hidden="true"></i> Feedback non enregistré
                                            </span>
                                            <span v-else class="chatbot-feedback-msg chatbot-feedback-msg--success">
                                                <i class="fas fa-check" aria-hidden="true"></i> Merci pour votre feedback ({{ feedbackState[message.id].useful ? 'utile' : 'pas utile' }})
                                            </span>
                                        </template>
                                    </div>

                                    <!-- Diagnostic réservé à l'administrateur (masqué par défaut) -->
                                    <div v-if="user.role === 'admin' && message.meta" class="chatbot-admin-diag">
                                        <details class="chatbot-diag-details">
                                            <summary class="chatbot-diag-summary">
                                                <i class="fas fa-cog"></i> Diagnostic admin
                                            </summary>
                                            <div class="chatbot-diag-content">
                                                <span>Mode: <strong>{{ message.meta.mode }}</strong></span>
                                                <span v-if="message.meta.top_similarity !== undefined"> • Confiance: {{ (message.meta.top_similarity*100).toFixed(1) }}%</span>
                                                <span v-if="message.meta.latency_ms"> • Latence: {{ message.meta.latency_ms }} ms</span>
                                            </div>
                                        </details>
                                    </div>
                                </div>
                            </div>

                            <!-- Avatar Utilisateur -->
                            <div v-if="message.type === 'user'" class="chatbot-message-avatar chatbot-message-avatar--user" aria-hidden="true">
                                {{ user.username ? user.username[0].toUpperCase() : 'U' }}
                            </div>
                        </div>

                        <!-- Indicateur de Saisie (Typing) en temps réel pendant la requête -->
                        <div v-if="loading" class="chatbot-message-group chatbot-message-group--bot chatbot-typing-row">
                            <div class="chatbot-message-avatar" aria-hidden="true">
                                <i class="fas fa-robot"></i>
                            </div>
                            <div class="chatbot-bubble-wrap">
                                <div class="chatbot-bubble chatbot-bubble--bot chatbot-typing-bubble" aria-label="L'assistant formule une réponse">
                                    <span class="chatbot-typing-dot"></span>
                                    <span class="chatbot-typing-dot"></span>
                                    <span class="chatbot-typing-dot"></span>
                                </div>
                                <span class="chatbot-typing-label">Recherche dans la base de connaissances...</span>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Suggestions Contextuelles Dynamiques (après réponse) -->
                <div v-if="lastSuggestions && lastSuggestions.length && !loading" class="chatbot-suggestions-bar">
                    <span class="chatbot-suggestions-label">
                        <i class="fas fa-lightbulb"></i> Questions associées :
                    </span>
                    <div class="chatbot-chips-wrap">
                        <button 
                            v-for="(sugg, sIdx) in uniqueSuggestions(lastSuggestions).slice(0, 4)" 
                            :key="'last-sugg-' + sIdx"
                            type="button" 
                            class="chatbot-suggestion-chip" 
                            @click="handleSuggestionClick(sugg)"
                        >
                            <span>{{ sugg }}</span>
                        </button>
                    </div>
                </div>

                <!-- Zone de Saisie Conversationnelle -->
                <div class="chatbot-input-area">
                    <!-- Dropdown d'Autocomplétion Popup -->
                    <div v-if="showAutocomplete && autocompleteSuggestions.length" class="chatbot-autocomplete-popup" role="listbox">
                        <button 
                            v-for="(sugg, idx) in autocompleteSuggestions.slice(0, 5)" 
                            :key="'ac-' + idx" 
                            type="button"
                            class="chatbot-autocomplete-item"
                            @click="selectAutocomplete(sugg)"
                            role="option"
                        >
                            <i class="fas fa-search chatbot-ac-icon" aria-hidden="true"></i>
                            <span class="chatbot-ac-text">{{ sugg }}</span>
                        </button>
                    </div>

                    <!-- Formulaire de saisie -->
                    <form @submit.prevent="sendMessage" class="chatbot-input-form">
                        <div class="chatbot-input-wrapper" :class="{ 'is-focused': isInputFocused }">
                            <textarea 
                                v-model="newMessage" 
                                ref="chatInputRef"
                                @input="onChatInput"
                                @focus="isInputFocused = true; onChatInput()"
                                @blur="isInputFocused = false"
                                @keydown="handleEnterKey"
                                placeholder="Posez votre question sur votre stage… (ex: convention, rapport, encadrant)" 
                                :disabled="loading"
                                rows="1"
                                class="chatbot-textarea"
                                aria-label="Message pour l'assistant intelligent"
                            ></textarea>

                            <div class="chatbot-input-actions">
                                <button 
                                    type="submit" 
                                    :disabled="loading || !newMessage.trim()" 
                                    class="chatbot-send-btn"
                                    aria-label="Envoyer le message"
                                    :title="loading ? 'Envoi en cours...' : 'Envoyer (Entrée)'"
                                >
                                    <i v-if="loading" class="fas fa-circle-notch fa-spin" aria-hidden="true"></i>
                                    <i v-else class="fas fa-paper-plane" aria-hidden="true"></i>
                                </button>
                            </div>
                        </div>

                        <div class="chatbot-input-hint">
                            <span class="chatbot-hint-shortcut">
                                <kbd>Entrée</kbd> pour envoyer &bull; <kbd>Maj</kbd> + <kbd>Entrée</kbd> pour retour à la ligne
                            </span>
                            <span v-if="newMessage.length > 0" class="chatbot-hint-counter">{{ newMessage.length }} car.</span>
                        </div>
                    </form>
                </div>
            </div>

    <!-- Edit User Modal -->
<div v-if="showEditModal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="editUserModalMainTitle" style="z-index:1300;">
    <div class="modal-content" style="max-width:750px; width:100%;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
            <h3 id="editUserModalMainTitle" style="margin:0; display:flex; align-items:center; gap:10px;">
                <i class="fas fa-chalkboard-teacher" style="color:#ED1C24;"></i>
                {{ editType === 'stagiaire' ? 'Modifier Stagiaire' : 'Gestion Encadrant' }}
                <span v-if="editType === 'encadrant'" style="font-size:14px; font-weight:400; color:#6c757d; margin-left:8px;">
                    ({{ encadrantStagiaires.length }}/5 stagiaires)
                </span>
            </h3>
            <button class="btn btn-secondary btn-sm" @click="closeEditModal" aria-label="Fermer la boîte de dialogue">
                <i class="fas fa-times"></i>
            </button>
        </div>

        <div v-if="user.role === 'RH'" style="font-size:12px; color:#495057; background:#e9ecef; padding:8px 12px; border-radius:4px; margin-bottom:14px; border-left:3px solid #ED1C24;">
            <i class="fas fa-info-circle" style="color:#ED1C24;"></i>
            Note : Le RH est autorisé à modifier uniquement le <strong>Département</strong> et le <strong>Type de stage</strong>.
        </div>

        <!-- Informations de l'utilisateur -->
        <div class="form-group">
            <label>Nom d'utilisateur</label>
            <input v-model="editUser.username" type="text" class="form-control" :disabled="user.role === 'RH'" :style="user.role === 'RH' ? 'background:#f8f9fa; cursor:not-allowed;' : ''" required>
        </div>
        <div class="form-group">
            <label>Email</label>
            <input v-model="editUser.email" type="email" class="form-control" :disabled="user.role === 'RH'" :style="user.role === 'RH' ? 'background:#f8f9fa; cursor:not-allowed;' : ''" required>
        </div>
        <div class="form-group" v-if="editType === 'encadrant'">
            <label>Fonction</label>
            <select v-model="editUser.fonction" class="form-control" :disabled="user.role === 'RH'" :style="user.role === 'RH' ? 'background:#f8f9fa; cursor:not-allowed;' : ''">
                <option value="">Sélectionner une fonction</option>
                <option v-for="f in fonctionOptions" :key="'edit-fonc-' + f" :value="f">{{ f }}</option>
            </select>
        </div>
        <div class="form-group" v-if="editType === 'encadrant' || editType === 'stagiaire'">
            <label>Département</label>
            <select v-model="editUser.departement" class="form-control" required>
                <option value="">Sélectionner un département</option>
                <option v-for="dep in departmentOptions" :key="'edit-dep-' + dep" :value="dep">{{ dep }}</option>
            </select>
        </div>
        <div class="form-group" v-if="editType === 'stagiaire'">
            <label>Type de stage</label>
            <select v-model="editUser.type_stage" class="form-control">
                <option value="">Sélectionner un type de stage</option>
                <option value="Stage été">Stage été</option>
                <option value="Stage technicien">Stage technicien</option>
                <option value="PFE">PFE</option>
            </select>
        </div>


        <!-- ===== SECTION GESTION DES STAGIAIRES (UNIQUEMENT POUR ENCADRANT) ===== -->
        <div v-if="editType === 'encadrant'" style="margin-top:20px; border-top:1px solid #e5e7eb; padding-top:16px;">
            <h4 style="margin:0 0 12px 0; display:flex; align-items:center; gap:8px;">
                <i class="fas fa-users" style="color:#ED1C24;"></i>
                Stagiaires affectés
                <span style="font-size:13px; font-weight:400; color:#6c757d;">
                    ({{ encadrantStagiaires.length }}/5)
                </span>
            </h4>

            <!-- ✅ MESSAGES DE SUCCÈS / ERREUR APRÈS AFFECTATION -->
            <div v-if="encadrantStagiairesSuccess" class="success" style="padding:10px 15px; margin-bottom:12px; background:#d4edda; border-radius:6px; color:#155724; border:1px solid #c3e6cb; display:flex; align-items:center; gap:10px; font-weight:500;">
                <i class="fas fa-check-circle" style="font-size:18px; color:#28a745;"></i>
                <span>{{ encadrantStagiairesSuccess }}</span>
                <button @click="encadrantStagiairesSuccess = ''" style="margin-left:auto; background:none; border:none; color:#155724; cursor:pointer; font-size:16px;">
                    <i class="fas fa-times"></i>
                </button>
            </div>

            <div v-if="encadrantStagiairesError" class="error" style="padding:10px 15px; margin-bottom:12px; background:#f8d7da; border-radius:6px; color:#721c24; border:1px solid #f5c6cb; display:flex; align-items:center; gap:10px; font-weight:500;">
                <i class="fas fa-exclamation-circle" style="font-size:18px; color:#dc3545;"></i>
                <span>{{ encadrantStagiairesError }}</span>
                <button @click="encadrantStagiairesError = ''" style="margin-left:auto; background:none; border:none; color:#721c24; cursor:pointer; font-size:16px;">
                    <i class="fas fa-times"></i>
                </button>
            </div>


            <!-- Liste des stagiaires affectés -->
            <div v-if="encadrantStagiaires.length > 0" style="margin-bottom:15px; overflow-x:auto;">
                <table class="table table-sm" style="font-size:13px; width:100%;">
                    <thead>
                        <tr style="background:#f8f9fa;">
                            <th style="padding:8px 10px; text-align:left;">Stagiaire</th>
                            <th style="padding:8px 10px; text-align:left;">Email</th>
                            <th style="padding:8px 10px; text-align:center;">Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr v-for="s in encadrantStagiaires" :key="s.id" style="border-bottom:1px solid #e9ecef;">
                            <td style="padding:8px 10px; vertical-align:middle;">
                                <strong style="color:#1a1a1a;">{{ s.prenom || '' }} {{ s.nom || '' }}</strong>
                                <br><small style="color:#6c757d;">@{{ s.username }}</small>
                            </td>
                            <td style="padding:8px 10px; vertical-align:middle;">
                                <!-- ✅ Email cliquable (mailto) -->
                                <a v-if="s.email" 
                                   :href="'mailto:' + s.email" 
                                   style="color:#1a73e8; text-decoration:underline; font-weight:500;"
                                   target="_blank">
                                    <i class="fas fa-envelope" style="font-size:11px; margin-right:4px;"></i>
                                    {{ s.email }}
                                </a>
                                <span v-else class="text-muted" style="color:#6c757d;">Email non disponible</span>
                            </td>
                            <td style="padding:8px 10px; vertical-align:middle; text-align:center;">
                                <button class="btn btn-danger btn-sm" @click="desaffecterStagiaireFromEncadrant(s.id)" title="Désaffecter ce stagiaire" style="padding:4px 12px; font-size:12px;">
                                    <i class="fas fa-unlink"></i> Désaffecter
                                </button>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <div v-else style="padding:12px; background:#f8f9fa; border-radius:4px; margin-bottom:15px; color:#6c757d; text-align:center; border:1px dashed #d1d5db;">
                <i class="fas fa-info-circle" style="font-size:16px;"></i>
                <span style="display:block; margin-top:4px;">Aucun stagiaire affecté à cet encadrant.</span>
            </div>

            <!-- Affecter un nouveau stagiaire -->
            <div style="background:#f8f9fa; padding:15px; border-radius:6px; border:1px solid #e9ecef;">
                <label style="font-weight:600; font-size:13px; display:block; margin-bottom:8px; color:#333;">
                    <i class="fas fa-plus-circle" style="color:#ED1C24;"></i> Affecter un stagiaire
                </label>
                <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
                    <select v-model="selectedStagiaireForEncadrant" class="form-control" style="flex:2; min-width:200px; height:38px; font-size:13px; border-radius:4px; border:1px solid #d1d5db; padding:0 10px;">
                        <option value="">-- Sélectionner un stagiaire --</option>
                        <option v-for="s in stagiairesDisponiblesList" :key="'disp-' + s.id" :value="s.id">
                            {{ s.prenom || '' }} {{ s.nom || '' }} (@{{ s.username }})
                        </option>
                    </select>
                    
                    <!-- ✅ Bouton Affecter en ROUGE -->
                    <button 
                        class="btn btn-danger" 
                        @click="affecterStagiaireToEncadrant()" 
                        :disabled="!selectedStagiaireForEncadrant || encadrantStagiaires.length >= 5"
                        style="
                            background: #ED1C24; 
                            border: none; 
                            color: white; 
                            font-weight: 700; 
                            height: 38px;
                            padding: 0 25px;
                            border-radius: 4px;
                            font-size: 13px;
                            cursor: pointer;
                            display: flex;
                            align-items: center;
                            gap: 6px;
                            white-space: nowrap;
                            transition: all 0.2s ease;
                        "
                        @mouseenter="!($event.target.disabled) ? this.style.background='#c00a12' : null"
                        @mouseleave="!($event.target.disabled) ? this.style.background='#ED1C24' : null"
                    >
                        <i class="fas fa-link"></i> Affecter
                    </button>
                </div>
                
                <!-- Messages d'information -->
                <div style="margin-top:8px;">
                    <small v-if="encadrantStagiaires.length >= 5" style="color:#dc3545; display:block;">
                        <i class="fas fa-exclamation-triangle"></i> Maximum 5 stagiaires atteint.
                    </small>
                    <small v-else-if="stagiairesDisponiblesList.length === 0 && encadrantStagiaires.length < 5" style="color:#6c757d; display:block;">
                        <i class="fas fa-info-circle"></i> Aucun stagiaire disponible.
                    </small>
                    <small v-else style="color:#28a745; display:block;">
                        <i class="fas fa-check-circle"></i> {{ 5 - encadrantStagiaires.length }} place(s) disponible(s)
                    </small>
                </div>
            </div>
        </div>

        <!-- ===== BOUTONS ENREGISTRER ET FERMER ===== -->
        <div style="margin-top:20px; display:flex; gap:10px; justify-content:flex-end; border-top:1px solid #e9ecef; padding-top:15px;">
            <button class="btn btn-secondary" @click="closeEditModal" style="padding:8px 24px; border-radius:4px; font-size:14px; border:1px solid #d1d5db; background:white; color:#495057; cursor:pointer;">
                <i class="fas fa-times"></i> Fermer
            </button>
            <button 
                class="btn btn-danger" 
                @click="updateUser" 
                style="
                    padding:8px 24px; 
                    border-radius:4px; 
                    font-size:14px; 
                    background:#ED1C24; 
                    border:none; 
                    color:white; 
                    font-weight:600; 
                    cursor:pointer;
                    transition: all 0.2s ease;
                "
                @mouseenter="this.style.background='#c00a12'"
                @mouseleave="this.style.background='#ED1C24'"
            >
                <i class="fas fa-save"></i> Enregistrer
            </button>
        </div>
    </div>
</div>
            <!-- Chatbot Stats Modal -->
            <div v-if="showChatbotStats && (user.role === 'admin' || user.role === 'RH')" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="chatbotStatsModalTitle" style="z-index:1300;">
                <div class="modal-content" style="max-width:640px; width:100%;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                        <h3 id="chatbotStatsModalTitle" style="margin:0;display:flex;align-items:center;gap:8px;"><i class='fas fa-chart-bar'></i> Statistiques Chatbot</h3>
                        <button class="btn btn-secondary btn-sm" @click="showChatbotStats=false" aria-label="Fermer la boîte de dialogue"><i class="fas fa-times"></i></button>
                    </div>
                    <div v-if="chatbotStatsLoading">
                        <div class="skeleton-line" style="width:60%;height:18px;margin-bottom:10px;"></div>
                        <div class="skeleton-line" style="width:40%;height:14px;margin-bottom:6px;"></div>
                        <div class="skeleton-line" style="width:80%;height:14px;margin-bottom:6px;"></div>
                        <div class="skeleton-line" style="width:50%;height:14px;margin-bottom:6px;"></div>
                    </div>
                    <div v-else-if="chatbotStats && !chatbotStats.error">
                        <div class="stats-grid" style="margin-top:8px;">
                            <div class="stat-item">
                                <div class="stat-label">Total requêtes</div>
                                <div class="stat-value">{{ chatbotStats.total_queries }}</div>
                            </div>
                            <div class="stat-item">
                                <div class="stat-label">Latence moyenne</div>
                                <div class="stat-value">{{ chatbotStats.avg_latency_ms }} ms</div>
                            </div>
                            <div class="stat-item">
                                <div class="stat-label">Réponses pertinentes</div>
                                <div class="stat-value">{{ chatbotStats.hits }}</div>
                                <div class="stat-sub">{{ chatbotHitRate }}% hit-rate</div>
                            </div>
                            <div class="stat-item">
                                <div class="stat-label">Faible confiance</div>
                                <div class="stat-value">{{ chatbotStats.low_confidence }}</div>
                                <div class="stat-sub">{{ chatbotLowRate }}% low</div>
                            </div>
                        </div>
                        <div style="margin-top:16px;">
                            <h4 style="margin:0 0 6px;font-size:15px;">Requêtes par rôle</h4>
                            <div v-if="chatbotStats.by_role && Object.keys(chatbotStats.by_role).length" style="display:flex;gap:10px;flex-wrap:wrap;">
                                <div v-for="(v,k) in chatbotStats.by_role" :key="k" style="padding:8px 12px;background:var(--grad-surface);border:1px solid var(--border);border-radius:8px;font-size:12px;">
                                    <strong>{{ k }}</strong><br>{{ v }} requêtes
                                </div>
                            </div>
                            <div v-else class="text-muted" style="font-size:12px;">Aucune donnée encore.</div>
                        </div>
                        <div style="margin-top:18px;font-size:11px;opacity:.7;">Hit = réponse non vide / mode valide. Faible confiance = similarité top < 0.30 ou échec matching RH.</div>
                    </div>
                    <div v-else class="error" style="margin-top:8px;">Impossible de charger les statistiques.</div>
                </div>
            </div>
            </div>
        </main>
    </div>
   
<!-- ============================================================ -->
<!-- MODALE CHANGER MOT DE PASSE -->
<!-- ============================================================ -->
<div v-if="showPasswordChange" class="modal-overlay password-modal-overlay" role="dialog" aria-modal="true" aria-labelledby="passwordChangeModalTitle">
    <div class="modal-content password-modal">
        <div class="password-modal-header">
            <h3 id="passwordChangeModalTitle">
                <span class="password-modal-header-icon"><i class="fas fa-key"></i></span>
                Changer mot de passe
            </h3>
            <button class="password-modal-close" @click="showPasswordChange = false" aria-label="Fermer la boîte de dialogue">
                <i class="fas fa-times"></i>
            </button>
        </div>
        <div class="password-modal-body">

        <!-- ÉTAPE 1: Formulaire -->
        <div v-if="passwordChangeStep === 'form'">
            <div class="password-modal-info">
                <i class="fas fa-info-circle"></i> 
                Un code de vérification sera envoyé à votre email.
            </div>
            
            <div class="form-group" style="margin-bottom:10px;">
                <label style="font-size:13px; font-weight:600; display:block; margin-bottom:4px; color:#1a1a1a;">
                    Mot de passe actuel <span style="color:#ED1C24;">*</span>
                </label>
                <input 
                    v-model="oldPassword" 
                    type="password" 
                    class="form-control" 
                    style="font-size:14px; padding:8px 12px; border-radius:4px; border:1px solid #d1d5db; height:38px;"
                    placeholder="Entrez votre mot de passe actuel"
                    required
                >
            </div>
            
            <div class="form-group" style="margin-bottom:8px;">
                <label style="font-size:13px; font-weight:600; display:block; margin-bottom:4px; color:#1a1a1a;">
                    Nouveau mot de passe
                    <span style="color:#6c757d; font-weight:400; font-size:11px;">
                        ({{ nouveauMotDePasse.length }}/8)
                    </span>
                </label>
                <input 
                    v-model="nouveauMotDePasse" 
                    type="password" 
                    class="form-control" 
                    style="font-size:14px; padding:8px 12px; border-radius:4px; border:1px solid #d1d5db; height:38px;"
                    placeholder="Minimum 8 caractères"
                    required 
                    minlength="8"
                >
            </div>
            
            <!-- Indicateur de force -->
            <div v-if="nouveauMotDePasse.length > 0" style="margin-bottom:8px;">
                <div style="display:flex; align-items:center; gap:8px;">
                    <span style="font-size:10px; font-weight:600; color:#6c757d;">Force :</span>
                    <div style="flex:1; height:4px; background:#e5e7eb; border-radius:2px; overflow:hidden;">
                        <div 
                            :style="{
                                width: getPasswordStrength(nouveauMotDePasse) + '%',
                                height: '4px',
                                background: getPasswordColor(nouveauMotDePasse),
                                borderRadius: '2px',
                                transition: 'width 0.5s ease'
                            }"
                        ></div>
                    </div>
                    <span style="font-size:10px; font-weight:600; min-width:40px; color:#6c757d;">
                        {{ getPasswordLabel(nouveauMotDePasse) }}
                    </span>
                </div>
            </div>
            
            <div class="form-group" style="margin-bottom:12px;">
                <label style="font-size:13px; font-weight:600; display:block; margin-bottom:4px; color:#1a1a1a;">
                    Confirmer <span style="color:#ED1C24;">*</span>
                </label>
                <input 
                    v-model="confirmationMotDePasse" 
                    type="password" 
                    class="form-control" 
                    style="font-size:14px; padding:8px 12px; border-radius:4px; border:1px solid #d1d5db; height:38px;"
                    placeholder="Répétez le mot de passe"
                    required
                    :class="{
                        'is-invalid': confirmationMotDePasse && nouveauMotDePasse !== confirmationMotDePasse,
                        'is-valid': confirmationMotDePasse && nouveauMotDePasse === confirmationMotDePasse
                    }"
                >
                <div v-if="confirmationMotDePasse && nouveauMotDePasse !== confirmationMotDePasse" 
                     style="color:#dc3545; font-size:10px; margin-top:2px;">
                    <i class="fas fa-times-circle"></i> Ne correspond pas
                </div>
                <div v-else-if="confirmationMotDePasse && nouveauMotDePasse === confirmationMotDePasse" 
                     style="color:#28a745; font-size:10px; margin-top:2px;">
                    <i class="fas fa-check-circle"></i> Correspond
                </div>
            </div>
            
            <button 
                @click="initPasswordChange" 
                class="btn btn-primary w-100" 
                style="
                    font-size:14px; 
                    padding:10px 16px; 
                    background: #ED1C24; 
                    border: none; 
                    color: white; 
                    font-weight:600; 
                    border-radius:6px;
                    cursor: pointer;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    gap:8px;
                    transition: all 0.15s ease;
                    height:42px;
                "
                :disabled="passwordChangeLoading || !oldPassword || !nouveauMotDePasse || nouveauMotDePasse !== confirmationMotDePasse || nouveauMotDePasse.length < 8"
                @mouseenter="this.style.background='#c00a12'"
                @mouseleave="this.style.background='#ED1C24'"
            >
                <span v-if="!passwordChangeLoading">
                    <i class="fas fa-paper-plane"></i>
                    Envoyer le code de vérification
                </span>
                <span v-else>
                    <i class="fas fa-spinner fa-spin"></i>
                    Envoi en cours...
                </span>
            </button>
        </div>
        
        <!-- ÉTAPE 2: Vérification -->
        <div v-if="passwordChangeStep === 'verify'">
            <div style="font-size:12px; color:#28a745; background:#d4edda; padding:8px 12px; border-radius:4px; margin-bottom:12px;">
                <i class="fas fa-check-circle"></i> 
                Un code a été envoyé à votre email.
            </div>
            
            <div class="form-group" style="margin-bottom:12px;">
                <label style="font-size:13px; font-weight:600; display:block; margin-bottom:4px; color:#1a1a1a;">
                    Code de vérification <span style="color:#ED1C24;">*</span>
                </label>
                <input 
                    v-model="verificationCode" 
                    type="text" 
                    class="form-control" 
                    style="font-size:20px; padding:8px 12px; text-align:center; letter-spacing:8px; font-weight:700; border-radius:4px; border:1px solid #d1d5db; height:46px;"
                    placeholder="6 chiffres"
                    maxlength="6"
                    required
                >
                <small style="font-size:10px; color:#6c757d; display:block; margin-top:4px;">
                    <i class="fas fa-clock"></i> Expire dans 10 minutes
                </small>
            </div>
            
            <div style="display:flex; gap:8px;">
                <button 
                    @click="verifyPasswordChange" 
                    class="btn btn-danger" 
                    style="
                        flex:2; 
                        font-size:14px; 
                        padding:10px 16px; 
                        background:#28a745; 
                        border:none; 
                        color:white; 
                        font-weight:600; 
                        border-radius:6px;
                        cursor:pointer;
                        height:42px;
                    "
                    :disabled="passwordChangeLoading || verificationCode.length !== 6"
                >
                    <span v-if="!passwordChangeLoading">
                        <i class="fas fa-check"></i> Vérifier et changer
                    </span>
                    <span v-else>
                        <i class="fas fa-spinner fa-spin"></i> Vérification...
                    </span>
                </button>
                <button 
                    @click="resendVerificationCode" 
                    class="btn btn-outline-secondary" 
                    style="
                        flex:1; 
                        font-size:12px; 
                        padding:10px 12px; 
                        border-radius:6px;
                        border:1px solid #d1d5db;
                        background:white;
                        color:#495057;
                        cursor:pointer;
                        height:42px;
                    "
                    :disabled="resendCooldown > 0 || passwordChangeLoading"
                >
                    <i class="fas fa-redo"></i>
                    <span v-if="resendCooldown > 0">{{ resendCooldown }}s</span>
                    <span v-else>Renvoyer</span>
                </button>
            </div>
            
            <button 
                @click="cancelPasswordChange" 
                class="btn btn-secondary w-100" 
                style="
                    font-size:12px; 
                    padding:8px 12px; 
                    margin-top:8px; 
                    border-radius:6px;
                    border:1px solid #d1d5db;
                    background:#f8f9fa;
                    color:#6c757d;
                    cursor:pointer;
                    height:36px;
                "
            >
                <i class="fas fa-arrow-left"></i> Retour
            </button>
        </div>
        
        <!-- ÉTAPE 3: Succès -->
        <div v-if="passwordChangeStep === 'success'">
            <div style="text-align:center; padding:20px 0;">
                <div style="font-size:48px; color:#28a745; margin-bottom:10px;">
                    <i class="fas fa-check-circle"></i>
                </div>
                <h4 style="color:#28a745; margin:0 0 6px 0; font-size:18px;">Mot de passe changé !</h4>
                <p style="font-size:13px; color:#6c757d; margin:0;">
                    Votre mot de passe a été mis à jour avec succès.
                </p>
                <button 
                    @click="showPasswordChange = false" 
                    class="btn btn-primary" 
                    style="
                        margin-top:16px;
                        background: #ED1C24;
                        border: none;
                        color: white;
                        font-weight:600;
                        border-radius:6px;
                        padding:10px 24px;
                        cursor:pointer;
                    "
                >
                    <i class="fas fa-check"></i> Fermer
                </button>
            </div>
        </div>
        
        <!-- Messages -->
        <div v-if="passwordChangeError" style="font-size:12px; color:#dc3545; background:#f8d7da; padding:8px 12px; border-radius:4px; margin-top:8px;">
            <i class="fas fa-exclamation-circle"></i> {{ passwordChangeError }}
        </div>
        <div v-if="passwordChangeSuccess && passwordChangeStep === 'verify'" style="font-size:12px; color:#28a745; background:#d4edda; padding:8px 12px; border-radius:4px; margin-top:8px;">
            <i class="fas fa-check-circle"></i> {{ passwordChangeSuccess }}
        </div>
    </div>
</div>



    <div v-if="showCommentModal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="commentModalTitle" style="z-index:1300;">
        <div class="modal-content" style="max-width:500px; width:100%;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
                <h3 id="commentModalTitle" style="margin:0; display:flex; align-items:center; gap:10px;">
                    <i class="fas fa-comment" style="color:#ED1C24;"></i>
                    Commentaire RH
                </h3>
                <button class="btn btn-secondary btn-sm" @click="showCommentModal = false" aria-label="Fermer la boîte de dialogue">
                    <i class="fas fa-times"></i>
                </button>
            </div>
            
            <div class="form-group">
                <label>Commentaire</label>
                <textarea v-model="commentModalText" 
                          class="form-control" 
                          rows="4" 
                          placeholder="Ajouter un commentaire sur cette demande d'attestation..."
                          style="resize:vertical;"></textarea>
                <small class="text-muted">
                    <i class="fas fa-info-circle"></i> 
                    Le commentaire sera visible par le stagiaire
                </small>
            </div>
            
            <div style="display: flex; gap: 12px; margin-top: 16px; flex-wrap:wrap;">
                <button @click="saveComment" class="btn btn-primary" style="flex:1; min-width:100px;">
                    <i class="fas fa-save"></i> Enregistrer
                </button>
                <button @click="showCommentModal = false" class="btn btn-secondary" style="flex:1; min-width:100px;">
                    <i class="fas fa-times"></i> Annuler
                </button>
            </div>
        </div>
    </div>

    <!-- Modal Édition Attestation -->
    <div v-if="showEditAttestationModal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="editAttestationModalTitle" style="z-index:1300;">
        <div class="modal-content" style="max-width:600px; width:100%;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
                <h3 id="editAttestationModalTitle" style="margin:0; display:flex; align-items:center; gap:10px;">
                    <i class="fas fa-edit" style="color:#ED1C24;"></i>
                    Modifier l'attestation
                </h3>
                <button class="btn btn-secondary btn-sm" @click="showEditAttestationModal = false" aria-label="Fermer la boîte de dialogue">
                    <i class="fas fa-times"></i>
                </button>
            </div>
            
            <div class="form-group">
                <label>Établissement d'accueil du stage <span style="color:red;">*</span></label>
                <input v-model="editAttestationForm.organisation" type="text" class="form-control" required maxlength="255">
            </div>
            <div class="form-group">
                <label>Sujet / Département</label>
                <input v-model="editAttestationForm.sujet" type="text" class="form-control" required>
            </div>
            <div class="row">
                <div class="col-md-6">
                    <div class="form-group">
                        <label>Type de stage</label>
                        <select v-model="editAttestationForm.type_stage" class="form-control" required>
                            <option value="">Sélectionner</option>
                            <option value="Stage été">Stage été</option>
                            <option value="PFE">PFE</option>
                            <option value="Stage technicien">Stage technicien</option>
                        </select>
                    </div>
                </div>
                <div class="col-md-6">
                    <div class="form-group">
                        <label>CIN</label>
                        <input v-model="editAttestationForm.cin" type="text" class="form-control" placeholder="12345678" maxlength="8">
                    </div>
                </div>
            </div>
            <div class="row">
                <div class="col-md-6">
                    <div class="form-group">
                        <label>Date début</label>
                        <input v-model="editAttestationForm.date_debut" type="date" class="form-control" required>
                    </div>
                </div>
                <div class="col-md-6">
                    <div class="form-group">
                        <label>Date fin</label>
                        <input v-model="editAttestationForm.date_fin" type="date" class="form-control" required>
                    </div>
                </div>
            </div>
            
            <div style="display: flex; gap: 12px; margin-top: 16px; flex-wrap:wrap;">
                <button @click="updateAttestation" class="btn btn-primary" style="flex:1; min-width:100px;">
                    <i class="fas fa-save"></i> Enregistrer
                </button>
                <button @click="showEditAttestationModal = false" class="btn btn-secondary" style="flex:1; min-width:100px;">
                    <i class="fas fa-times"></i> Annuler
                </button>
            </div>
        </div>
    </div>

    <!-- Modal Historique d'Audit Attestation -->
    <div v-if="showAuditModal" class="modal-overlay modal-historique-audit" role="dialog" aria-modal="true" aria-labelledby="auditModalTitle" style="z-index:1300;">
        <div class="modal-content" style="max-width:700px; width:100%; max-height:85vh; display:flex; flex-direction:column;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; border-bottom:1px solid #dee2e6; padding-bottom:10px;">
                <h3 id="auditModalTitle" style="margin:0; display:flex; align-items:center; gap:10px; font-size:1.25rem;">
                    <i class="fas fa-history" style="color:#1E293B;"></i>
                    Historique de la demande #{{ auditTargetAttestation?.id }}
                </h3>
                <button class="btn btn-secondary btn-sm" @click="closeAuditModal" aria-label="Fermer la boîte de dialogue">
                    <i class="fas fa-times"></i>
                </button>
            </div>

            <!-- Résumé stagiaire et demande -->
            <div v-if="auditTargetAttestation" style="background:#f8f9fa; border-radius:6px; padding:10px 14px; margin-bottom:14px; font-size:13px; border:1px solid #e9ecef;">
                <div><strong>Stagiaire :</strong> {{ auditTargetAttestation.stagiaire_prenom }} {{ auditTargetAttestation.stagiaire_nom }} ({{ auditTargetAttestation.stagiaire_username }})</div>
                <div><strong>Organisation :</strong> {{ auditTargetAttestation.organisation || '-' }} | <strong>Sujet :</strong> {{ auditTargetAttestation.sujet || '-' }}</div>
                <div><strong>Statut actuel :</strong> {{ auditTargetAttestation.statut }}</div>
            </div>

            <!-- État de chargement -->
            <div v-if="auditLoading" class="text-center my-4">
                <i class="fas fa-spinner fa-spin fa-2x text-primary"></i>
                <div class="mt-2 text-muted">Chargement des événements d'audit...</div>
            </div>

            <!-- État d'erreur -->
            <div v-else-if="auditError" class="alert alert-danger my-3">
                <i class="fas fa-exclamation-triangle me-2"></i> {{ auditError }}
            </div>

            <!-- État vide -->
            <div v-else-if="auditEvents.length === 0" class="alert alert-info my-3 text-center">
                <i class="fas fa-info-circle me-2"></i> Aucun événement d'audit enregistré pour cette attestation.
            </div>

            <!-- Liste des événements du plus récent au plus ancien -->
            <div v-else style="overflow-y:auto; flex:1; padding-right:6px;">
                <div v-for="ev in auditEvents" :key="ev.id" style="border:1px solid #e2e8f0; border-radius:8px; padding:12px; margin-bottom:10px; background:#ffffff;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <span :class="getAuditActionBadgeClass(ev.action)">
                            {{ formatAuditAction(ev.action) }}
                        </span>
                        <small style="color:#64748b;">
                            <i class="far fa-clock"></i> {{ ev.created_at }}
                        </small>
                    </div>
                    <div style="font-size:13px; color:#334155; margin-bottom:4px;">
                        <strong>Acteur :</strong> {{ ev.acteur_nom || 'Utilisateur inconnu' }} 
                        <span style="color:#64748b;">({{ ev.acteur_role || 'Rôle non spécifié' }})</span>
                    </div>

                    <!-- Détails structurés selon l'action -->
                    <div v-if="ev.details" style="font-size:12px; background:#f1f5f9; padding:8px 10px; border-radius:4px; margin-top:6px; color:#1e293b;">
                        <div v-if="ev.details.ancien_statut && ev.details.nouveau_statut">
                            <strong>Statut :</strong> {{ ev.details.ancien_statut }} ➔ <span style="font-weight:600;">{{ ev.details.nouveau_statut }}</span>
                        </div>
                        <div v-if="ev.details.champs_modifies && ev.details.champs_modifies.length">
                            <strong>Champs modifiés :</strong> {{ ev.details.champs_modifies.join(', ') }}
                        </div>
                        <div v-if="ev.details.commentaire_rh">
                            <strong>Commentaire RH :</strong> « {{ ev.details.commentaire_rh }} »
                        </div>
                        <div v-if="ev.details.organisation">
                            <strong>Organisation :</strong> {{ ev.details.organisation }}
                        </div>
                        <div v-if="ev.details.sujet">
                            <strong>Sujet :</strong> {{ ev.details.sujet }}
                        </div>
                        <div v-if="ev.details.type_stage">
                            <strong>Type de stage :</strong> {{ ev.details.type_stage }}
                        </div>
                        <div v-if="ev.details.date_debut && ev.details.date_fin">
                            <strong>Période :</strong> {{ ev.details.date_debut }} → {{ ev.details.date_fin }}
                        </div>
                        <div v-if="ev.details.statut_initial">
                            <strong>Statut initial :</strong> {{ ev.details.statut_initial }}
                        </div>
                        <div v-if="ev.details.statut_avant_suppression">
                            <strong>Statut avant suppression :</strong> {{ ev.details.statut_avant_suppression }}
                        </div>
                    </div>
                </div>
            </div>

            <div style="display:flex; justify-content:flex-end; margin-top:14px; border-top:1px solid #dee2e6; padding-top:10px;">
                <button @click="closeAuditModal" class="btn btn-secondary btn-sm">
                    Fermer
                </button>
            </div>
        </div>
    </div>

    `
    
}).mount('#app');