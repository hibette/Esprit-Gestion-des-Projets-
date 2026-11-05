import os
import re
import unicodedata
import time
import threading
import logging
from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
import json
from collections import deque

import pandas as pd

logger = logging.getLogger(__name__)

try:
    from sentence_transformers import SentenceTransformer
    import numpy as np
    from numpy.linalg import norm
    _EMBEDDING_AVAILABLE = True
except Exception as e:  # pragma: no cover
    logger.warning(f"[CHATBOT_SERVICE] Embedding stack not available ({e}), fallback to keyword mode.")
    _EMBEDDING_AVAILABLE = False
    SentenceTransformer = None
    np = None

try:
    from rapidfuzz import fuzz
    _FUZZY_AVAILABLE = True
except Exception as e:  # pragma: no cover
    logger.warning(f"[CHATBOT_SERVICE] rapidfuzz not available ({e}), fallback to naive match.")
    _FUZZY_AVAILABLE = False
    fuzz = None


def normalize(text: str) -> str:
    if not isinstance(text, str):
        return ''
    import unicodedata, re
    text = text.lower()
    text = ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')
    text = re.sub(r'[^a-z0-9 ]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


@dataclass
class QAItem:
    question: str
    answer: str
    norm_q: str
    lang: str = ''  # 'en' or 'fr' or '' if unknown


class ChatbotService:
    """Service centralisé pour Q/A rôle-dépendant avec cache + embeddings."""
    _instance = None
    _lock = threading.Lock()

    @staticmethod
    def instance():
        if not ChatbotService._instance:
            with ChatbotService._lock:
                if not ChatbotService._instance:
                    ChatbotService._instance = ChatbotService()
        return ChatbotService._instance

    def __init__(self):
        self._cache: Dict[str, Dict] = {}
        self._model = None
        # Stats agrégées
        self._stats = {
            'total_queries': 0,
            'by_role': {},
            'hits': 0,
            'low_confidence': 0,
            'avg_latency_ms': 0.0
        }
        # Feedback aggregation { norm_question: {useful: int, not_useful: int} }
        self._feedback: Dict[str, Dict[str, int]] = {}
        self._feedback_lock = threading.Lock()
        # Boost RH (nom complet) -> int
        self._rh_boost: Dict[str, int] = {}
        # Historique des dernières questions posées par rôle (pour diversité suggestions UI)
        self._recent_queries: Dict[str, deque] = { 'encadrant': deque(maxlen=30), 'stagiaire': deque(maxlen=30) }
        # Fréquence d'utilisation des questions (norm) par rôle
        self._freq: Dict[str, Dict[str, int]] = { 'encadrant': {}, 'stagiaire': {} }
        self._storage_dir = None  # défini dynamiquement au premier call ask()
        if _EMBEDDING_AVAILABLE:
            try:
                hf_revision = os.getenv('HF_MODEL_REVISION')
                if hf_revision:
                    self._model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', revision=hf_revision)
                else:
                    self._model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
                logger.info('[CHATBOT_SERVICE] Embedding model loaded.')
            except Exception as e:
                logger.warning(f"[CHATBOT_SERVICE] Failed to load embedding model: {e}")
                self._model = None
        # Configuration des datasets par rôle
        self.role_cfg = {
            'encadrant': {
                'file': 'dataset_2025_encadrants_5000.xlsx',
                'question_col': 'Question_FR',
                'answer_col': 'Réponse_FR'
            },
            'stagiaire': {
                'file': 'stagiaires_final.xlsx',
                'question_col': 'Question_FR',
                'answer_col': 'Answer_FR',
            },
            'rh': {
                'file': 'employes_ooredoo_5000.xlsx'
            }
        }

    # ------------------- Public API -------------------
    def ask(self, role: str, question: str, base_dir: str) -> Dict:
        t0 = time.time()
        role_l = (role or '').lower()
        if role_l not in self.role_cfg:
            return {'response': 'Accès refusé.', 'meta': {'role': role_l, 'error': 'unknown-role'}}
        # Set storage directory once (embedding cache & feedback)
        if self._storage_dir is None:
            self._storage_dir = os.path.join(base_dir, 'storage')
            os.makedirs(self._storage_dir, exist_ok=True)
            self._load_feedback_file()
        question_norm = normalize(question)
        # Mise à jour usage (avant résolution pour pouvoir influencer suggestions)
        if role_l in ('encadrant','stagiaire') and question_norm:
            self._track_usage(role_l, question_norm)
        try:
            if role_l == 'rh':
                answer, suggestions, meta_extra = self._answer_rh(question_norm, base_dir)
            else:
                answer, suggestions, meta_extra = self._answer_qa(role_l, question_norm, base_dir)
            latency = int((time.time() - t0) * 1000)
            meta = {
                'role': role_l,
                'latency_ms': latency,
                **meta_extra
            }
            # Enregistrer stats
            self._update_stats(role_l, meta)
            return {
                'response': answer,
                'suggestions': suggestions,
                'meta': meta
            }
        except Exception as e:
            logger.error(f"[CHATBOT_SERVICE] Error processing ask: {e}", exc_info=True)
            return {'response': 'Erreur interne chatbot.', 'meta': {'role': role_l, 'error': str(e)}}

    # ------------------- Suggestions externes (pour UI) -------------------
    def get_suggestions(self, role: str, base_dir: str, limit: int = 6) -> List[str]:
        role_l = (role or '').lower()
        if role_l not in self.role_cfg or role_l == 'rh':
            return []
        data = self._load_role_dataset(role_l, base_dir)
        if not data or 'items' not in data:
            return []
        # Récupérer embeddings si disponibles pour faire un léger shuffle diversity selon centroid récent
        items = data['items']
        recent = list(self._recent_queries.get(role_l, []))
        recent_set = set(recent)
        freq_map = self._freq.get(role_l, {})
        # Préparer base de score: feedback & inverse fréquence (favorise questions peu vues)
        base_scores = []  # (score, question, item)
        for it in items[:400]:  # limite scan
            fb = self._feedback.get(it.norm_q, {})
            fb_score = fb.get('useful', 0) - fb.get('not_useful', 0)
            freq = freq_map.get(it.norm_q, 0)
            rarity_bonus = 1.0 / (1 + freq)
            score = fb_score * 2 + rarity_bonus  # pondération simple
            # Légère pénalité si récemment utilisée (éviter redondance)
            if it.norm_q in recent_set:
                score -= 1.5
            base_scores.append((score, it.question, it))
        base_scores.sort(key=lambda x: x[0], reverse=True)
        # Diversification par jaccard tokens / suppression quasi-doublons
        def tok_set(q: str):
            return set(normalize(q).split())
        chosen = []
        chosen_tok = []
        seen_norm = set()
        for score, q, it in base_scores:
            n = normalize(q)
            if n in seen_norm:
                continue
            tset = tok_set(q)
            similar = False
            for existing_ts in chosen_tok:
                if not tset or not existing_ts:
                    continue
                overlap = len(tset & existing_ts) / max(1, len(tset | existing_ts))
                if overlap >= 0.75:
                    similar = True
                    break
            if similar:
                continue
            chosen.append(q)
            chosen_tok.append(tset)
            seen_norm.add(n)
            if len(chosen) >= limit:
                break
        return chosen

    # ------------------- Feedback handling -------------------
    def record_feedback(self, role: str, question: str, answer: str, useful: bool, meta: Optional[Dict]):
        if not question:
            return
        norm_q = normalize(question)
        with self._feedback_lock:
            entry = self._feedback.setdefault(norm_q, {'useful': 0, 'not_useful': 0})
            if useful:
                entry['useful'] += 1
            else:
                entry['not_useful'] += 1
            # Boost RH employee si feedback utile
            if useful and meta and meta.get('mode') == 'rh-employee' and role.lower() == 'rh':
                # Extraire le nom complet de la réponse (avant la première barre verticale)
                if answer:
                    full = answer.split('|', 1)[0].strip()
                    norm_full = normalize(full)
                    if norm_full:
                        self._rh_boost[norm_full] = self._rh_boost.get(norm_full, 0) + 1
        self._persist_feedback_async()

    def _feedback_file_path(self) -> Optional[str]:
        if not self._storage_dir:
            return None
        return os.path.join(self._storage_dir, 'chatbot_feedback.json')

    def _load_feedback_file(self):
        try:
            path = self._feedback_file_path()
            if path and os.path.isfile(path):
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        # Support ancien format (juste feedback) ou nouveau (feedback + rh_boost)
                        if 'feedback' in data or 'rh_boost' in data:
                            self._feedback = data.get('feedback', {})
                            self._rh_boost = data.get('rh_boost', {})
                        else:
                            self._feedback = data
                        logger.info(f"[CHATBOT_SERVICE] Feedback file loaded (fb={len(self._feedback)} boost={len(self._rh_boost)})")
        except Exception as e:
            logger.warning(f"[CHATBOT_SERVICE] Failed to load feedback file: {e}")

    def _persist_feedback_async(self):
        def _task():
            try:
                path = self._feedback_file_path()
                if not path:
                    return
                tmp = path + '.tmp'
                payload = {
                    'feedback': self._feedback,
                    'rh_boost': self._rh_boost
                }
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(payload, f, ensure_ascii=False, indent=2)
                os.replace(tmp, path)
            except Exception as e:
                logger.warning(f"[CHATBOT_SERVICE] Failed to persist feedback file: {e}")
        threading.Thread(target=_task, daemon=True).start()

    # ------------------- RH path -------------------
    def _answer_rh(self, q_norm: str, base_dir: str) -> Tuple[str, List[str], Dict]:
        data = self._load_role_dataset('rh', base_dir)
        if data is None:
            return (
                "Le service d'assistance RH est actuellement indisponible (dataset annuaire non configuré ou non autorisé). Veuillez contacter le support administratif.",
                [],
                {'mode': 'disabled', 'role': 'rh', 'status': 'dataset_unavailable'}
            )
        df = data['df']
        # Build (or reuse) index structures in cache
        if 'rh_index' not in data:
            employees = []
            dept_map = {}
            # Column name variants
            col_first = next((c for c in ['Prénom', 'First Name', 'Prenom'] if c in df.columns), None)
            col_last = next((c for c in ['Nom', 'Last Name'] if c in df.columns), None)
            col_email = next((c for c in ['Email', 'Courriel'] if c in df.columns), None)
            col_pos = next((c for c in ['Position', 'Poste', 'Titre'] if c in df.columns), None)
            col_dept = next((c for c in ['Département', 'Departement', 'Department'] if c in df.columns), None)
            col_addr = next((c for c in ['Adresse', 'Address', 'Adresse physique'] if c in df.columns), None)
            for _, row in df.iterrows():
                first = str(row.get(col_first, '')).strip() if col_first else ''
                last = str(row.get(col_last, '')).strip() if col_last else ''
                full = (first + ' ' + last).strip() if (first or last) else ''
                email = str(row.get(col_email, '')).strip() if col_email else ''
                pos = str(row.get(col_pos, '')).strip() if col_pos else ''
                dept = str(row.get(col_dept, '')).strip() if col_dept else ''
                addr = str(row.get(col_addr, '')).strip() if col_addr else ''
                norm_full = normalize(full)
                norm_email = normalize(email)
                norm_dept = normalize(dept)
                emp = {
                    'first': first,
                    'last': last,
                    'full': full,
                    'email': email,
                    'position': pos,
                    'dept': dept,
                    'address': addr,
                    'norm_full': norm_full,
                    'norm_email': norm_email,
                    'norm_dept': norm_dept
                }
                employees.append(emp)
                if norm_dept:
                    dept_map.setdefault(norm_dept, []).append(emp)
            data['rh_index'] = {
                'employees': employees,
                'dept_map': dept_map,
                'columns': {
                    'first': col_first, 'last': col_last, 'email': col_email,
                    'position': col_pos, 'dept': col_dept, 'address': col_addr
                }
            }
        idx = data['rh_index']
        employees = idx['employees']
        dept_map = idx['dept_map']

        def format_emp(e):
            parts = [f"{e['full']}"]
            if e.get('email'): parts.append(f"Email: {e['email']}")
            if e.get('position'): parts.append(f"Poste: {e['position']}")
            if e.get('dept'): parts.append(f"Département: {e['dept']}")
            if e.get('address'): parts.append(f"Adresse: {e['address']}")
            return " | ".join(parts)

        # Intent detection
        tokens = set(q_norm.split())
        is_list_depts = any(t in tokens for t in {'departements','departement','departments','department'}) and any(t in tokens for t in {'liste','list'})
        ask_all_depts = q_norm in {'departements','departement','departments','department'}
        page = 1
        import re
        m_page = re.search(r'page\s+(\d+)', q_norm)
        if m_page:
            try:
                page = max(1, int(m_page.group(1)))
            except Exception:
                page = 1

        # Department listing (global)
        if is_list_depts or ask_all_depts:
            dept_names = sorted({e['dept'] for e in employees if e['dept']})
            if not dept_names:
                return 'Aucun département défini dans la base.', [], {'mode': 'rh-dept-list', 'match_count': 0}
            resp = 'Départements disponibles (' + str(len(dept_names)) + '): ' + ' | '.join(dept_names)
            preview_limit = 50
            return resp, [], {
                'mode': 'rh-dept-list',
                'match_count': len(dept_names),
                'departments_preview': dept_names[:preview_limit]
            }

        # Try to detect department in query
        dept_hit = None
        for norm_dept in dept_map.keys():
            if not norm_dept:
                continue
            if norm_dept in tokens:
                dept_hit = norm_dept
                break
            if len(norm_dept) > 3 and re.search(r'\b' + re.escape(norm_dept) + r'\b', q_norm):
                dept_hit = norm_dept
                break
            if q_norm.startswith(norm_dept + ' page '):
                dept_hit = norm_dept
                break

        if dept_hit:
            emps = dept_map.get(dept_hit, [])
            if not emps:
                return 'Département trouvé mais sans employés listés.', [], {
                    'mode': 'rh-dept', 'dept': dept_hit, 'match_count': 0, 'employees': []
                }
            uniq = {}
            for e in emps:
                key = (e['full'], e['email'])
                if key not in uniq:
                    uniq[key] = e
            emps_unique = list(uniq.values())
            emps_sorted = sorted(emps_unique, key=lambda x: (x['last'] or x['full']))
            page_size = 10
            total = len(emps_sorted)
            total_pages = (total + page_size - 1) // page_size
            if page > total_pages:
                page = total_pages if total_pages else 1
            start = (page - 1) * page_size
            end = start + page_size
            preview = emps_sorted[start:end]
            lines = [f"- {e['full']} <{e['email']}> ({e['position']})" for e in preview]
            more = ''
            if page < total_pages:
                remaining = total - end
                if remaining > 0:
                    more = f"\n(Page {page}/{total_pages} — tapez '{emps_sorted[0]['dept']} page {page+1}' pour plus, {remaining} restants)"
            summary = f"Employés du département {emps_sorted[0]['dept']} (total={total}, page {page}/{total_pages}):\n" + '\n'.join(lines) + more
            employees_meta = [
                {
                    'full': e['full'],
                    'email': e['email'],
                    'position': e['position'],
                    'dept': e['dept'],
                    'address': e.get('address', '')
                } for e in preview
            ]
            suggestions = []
            if page < total_pages:
                suggestions.append(f"{emps_sorted[0]['dept']} page {page+1}")
            return summary, suggestions, {
                'mode': 'rh-dept', 'dept': emps_sorted[0]['dept'], 'match_count': len(emps_sorted), 'employees': employees_meta, 'page': page, 'total_pages': total_pages
            }

        # Email direct search
        if '@' in q_norm:
            q_raw = q_norm.replace(' at ', '@')
            match = next((e for e in employees if q_raw.replace(' ', '') in e['email'].lower().replace(' ', '')), None)
            if match:
                return format_emp(match), [], {'mode': 'rh-employee', 'match_count': 1, 'score': 100}

        # Clean query stop-words & contact intent keywords to isolate target name
        contact_words = {'numero', 'num', 'telephone', 'phone', 'tel', 'mobile', 'contact', 'info', 'infos', 'details', 'adresse', 'adreese', 'email', 'poste', 'departement', 'coordonnees'}
        cleaned_target = q_norm
        rh_prefixes = [
            'quelle est l adresse de', 'quelle est l adreese de', 'quelle est l adresse du', 'quelle est l adresse d',
            'quel est l email de', 'quel est l email du', 'quel est l email d',
            'quel est le poste de', 'quel est le poste du', 'quel est le departement de',
            'quel est le numero de', 'quel est le num de', 'quel est le tel de',
            'qui est', 'adresse de', 'adresse du', 'adresse d', 'adresse',
            'email de', 'email du', 'email d', 'email',
            'poste de', 'poste du', 'poste', 'coordonnees de', 'coordonnees du', 'coordonnees',
            'ou habite', 'ou se trouve', 'contact de', 'recherche de', 'recherche'
        ]
        for p in rh_prefixes:
            if cleaned_target.startswith(p + ' '):
                cleaned_target = cleaned_target[len(p):].strip()
                break
            elif (' ' + p + ' ') in cleaned_target:
                cleaned_target = cleaned_target.split(' ' + p + ' ', 1)[1].strip()
                break
        cleaned_target = re.sub(r'^(l |le |la |de |du |d |est |des |un |une |numero |num |tel |telephone )+', '', cleaned_target).strip()
        query_tokens = [t for t in cleaned_target.split() if t not in {'de','du','d','est','l','le','la','des','un','une','qui','who'} and t not in contact_words]
        clean_name_query = ' '.join(query_tokens)

        scored = []
        strong_matches = []
        for e in employees:
            base_name = e['norm_full']
            if not base_name:
                continue
            name_tokens = set(base_name.split())
            if not query_tokens:
                continue

            ratio = fuzz.token_sort_ratio(clean_name_query, base_name) if _FUZZY_AVAILABLE else (100 if clean_name_query in base_name else 0)
            q_tok_set = set(query_tokens)
            overlap = len(q_tok_set & name_tokens)

            # Per-token fuzzy match to support phonetic spelling variants (e.g. feriel vs feryel)
            fuzzy_token_match_count = 0
            for qt in query_tokens:
                if any((qt == nt or (_FUZZY_AVAILABLE and fuzz.ratio(qt, nt) >= 80)) for nt in name_tokens):
                    fuzzy_token_match_count += 1

            is_strong_match = (fuzzy_token_match_count == len(name_tokens)) or (ratio >= 85)
            score = ratio + (overlap * 20) + (40 if is_strong_match else 0)

            boost = self._rh_boost.get(base_name, 0)
            if boost:
                import math
                score += int(8 * math.log2(1 + boost))

            if is_strong_match:
                strong_matches.append((score, e))
            scored.append((score, e))

        # Check exact full-name match first
        exact_match = next((e for e in employees if e['norm_full'] == clean_name_query), None)
        if exact_match:
            return format_emp(exact_match), [], {'mode': 'rh-employee', 'match_count': 1, 'score': 100}

        scored.sort(key=lambda x: x[0], reverse=True)
        strong_matches.sort(key=lambda x: x[0], reverse=True)

        if strong_matches:
            if len(strong_matches) == 1:
                top_emp = strong_matches[0][1]
                return format_emp(top_emp), [], {'mode': 'rh-employee', 'match_count': 1, 'score': 100}
            else:
                sugs = [emp['full'] for _, emp in strong_matches[:6] if emp.get('full')]
                employees_meta = [
                    {
                        'full': emp['full'],
                        'email': emp['email'],
                        'position': emp['position'],
                        'dept': emp['dept'],
                        'address': emp.get('address', '')
                    } for _, emp in strong_matches[:6]
                ]
                return "Sélectionnez l'employé recherché :", sugs, {
                    'mode': 'rh-multi-match',
                    'match_count': len(strong_matches),
                    'query_name': clean_name_query.title(),
                    'candidates': sugs,
                    'employees': employees_meta
                }

        if scored and scored[0][0] >= 80:
            top_scored = [e for sc, e in scored if sc >= 80]
            if len(top_scored) == 1:
                return format_emp(top_scored[0]), [], {'mode': 'rh-employee', 'match_count': 1, 'score': scored[0][0]}
            else:
                sugs = [emp['full'] for emp in top_scored[:6] if emp.get('full')]
                employees_meta = [
                    {
                        'full': emp['full'],
                        'email': emp['email'],
                        'position': emp['position'],
                        'dept': emp['dept'],
                        'address': emp.get('address', '')
                    } for emp in top_scored[:6]
                ]
                return "Sélectionnez l'employé recherché :", sugs, {
                    'mode': 'rh-multi-match',
                    'match_count': len(top_scored),
                    'query_name': clean_name_query.title(),
                    'candidates': sugs,
                    'employees': employees_meta
                }

        suggestions = []
        employees_meta = []
        seen = set()
        for sc, e in scored:
            if e['full'] and e['full'] not in seen:
                suggestions.append(e['full'])
                employees_meta.append({
                    'full': e['full'],
                    'email': e['email'],
                    'position': e['position'],
                    'dept': e['dept'],
                    'address': e.get('address', '')
                })
                seen.add(e['full'])
            if len(suggestions) >= 6:
                break

        return "Sélectionnez l'employé recherché :", suggestions, {
            'mode': 'rh-multi-match',
            'match_count': len(employees_meta),
            'query_name': clean_name_query.title() if clean_name_query else q_norm.title(),
            'candidates': suggestions,
            'employees': employees_meta
        }

    # ------------------- QA path (stagiaire / encadrant) -------------------
    def _answer_qa(self, role: str, q_norm: str, base_dir: str) -> Tuple[str, List[str], Dict]:
        # Détection salutations avant tout coût (pas d'embeddings)
        if self._is_greeting(q_norm):
            return (
                "Bonjour ! Posez-moi une question plus précise sur les informations de votre base (ex: 'project tools', 'deadline report').",
                [],
                {'mode': 'greeting'}
            )
        data = self._load_role_dataset(role, base_dir)
        if data is None:
            return (
                f"Le service d'assistance pour le rôle {role} est temporairement indisponible (base de connaissances non chargée).",
                [],
                {'mode': 'disabled', 'role': role, 'status': 'dataset_unavailable'}
            )
        items: List[QAItem] = data.get('items', [])
        if not items:
            return 'Base de connaissances vide.', [], {'mode': 'empty'}
        # Embedding + similarité
        method = 'keyword'
        similarities = [0.0] * len(items)  # embedding cos
        fuzzy_scores = [0.0] * len(items)  # fuzzy partial ratio normalisé 0..1
        have_embeddings = self._model and data.get('embeddings') is not None
        candidate_indices = set()

        if have_embeddings:
            try:
                import numpy as np
                import torch
                with torch.no_grad():
                    q_emb = self._model.encode([q_norm])[0]
                emb_matrix = data['embeddings']
                sims = emb_matrix @ q_emb / (norm(emb_matrix, axis=1) * norm(q_emb) + 1e-9)
                similarities = sims.tolist()
                method = 'embeddings'

                # TOP-K Vectorized Pre-filtering: Pick top 35 candidates by embedding similarity
                num_cands = min(35, len(items))
                if num_cands > 0:
                    top_k_arr = np.argpartition(sims, -num_cands)[-num_cands:]
                    candidate_indices.update(top_k_arr.tolist())
            except Exception as e:
                logger.warning(f"[CHATBOT_SERVICE] Embedding similarity failed: {e}")

        # Fallback / supplement candidate selection if embeddings unavailable or pool small
        if not candidate_indices or not have_embeddings:
            query_tokens = set(q_norm.split())
            if query_tokens:
                for idx, it in enumerate(items):
                    it_tokens = set(it.norm_q.split())
                    if query_tokens & it_tokens:
                        candidate_indices.add(idx)
                        if len(candidate_indices) >= 45:
                            break
            if not candidate_indices:
                candidate_indices = set(range(min(35, len(items))))
            if not have_embeddings:
                similarities = [1.0 if q_norm in items[i].norm_q else 0.0 for i in range(len(items))]
                method = 'substring'

        # Fuzzy scoring ONLY on top candidate indices (eliminates 4,965 redundant Python loop steps)
        if _FUZZY_AVAILABLE:
            for idx in candidate_indices:
                try:
                    fs = fuzz.partial_ratio(q_norm, items[idx].norm_q) / 100.0
                except Exception:
                    fs = 0.0
                fuzzy_scores[idx] = fs
        else:
            for idx in candidate_indices:
                fuzzy_scores[idx] = 1.0 if q_norm in items[idx].norm_q else 0.0

        # Combinaison hybride: sim_final = 0.7*emb + 0.3*fuzzy (si emb dispo) sinon fuzzy seul
        final_scores = []
        for idx, it in enumerate(items):
            emb_s = similarities[idx]
            f_s = fuzzy_scores[idx]
            if have_embeddings:
                score = 0.7 * emb_s + 0.3 * f_s
            else:
                score = f_s
            # Bonus feedback utile - malus not_useful (léger pour ne pas sur-biaiser)
            fb = self._feedback.get(items[idx].norm_q, {})
            fb_delta = fb.get('useful', 0) - fb.get('not_useful', 0)
            if fb_delta:
                import math
                score += 0.05 * math.log2(1 + max(0, fb_delta)) if fb_delta > 0 else -0.03 * abs(fb_delta)
            # Pénalité de surexposition (fréquence)
            freq = self._freq.get(role, {}).get(items[idx].norm_q, 0)
            if freq > 3:
                score *= 1.0 - min(0.25, 0.04 * (freq - 3))  # max -25%
            final_scores.append(score)
        ranked = sorted(enumerate(final_scores), key=lambda x: x[1], reverse=True)[:7]
        top_answer = None
        # Diversification & dédup des suggestions
        raw_candidates: List[Tuple[int, float]] = []  # (index_item, similarity)
        for rank_idx, (i, sim) in enumerate(ranked):
            it = items[i]
            if rank_idx == 0:
                top_answer = (it.answer, sim, it.question)
            else:
                if sim > 0.22:  # seuil suggestions léger pour diversité
                    raw_candidates.append((i, sim))

        # Construire suggestions uniques & diversifiées (max 3)
        suggestions: List[str] = []
        seen_norm_sug = set()
        asked_norm = q_norm
        top_norm = normalize(top_answer[2]) if top_answer else ''
        def token_set(t: str) -> set:
            return set(normalize(t).split())
        for i, sim in raw_candidates:
            q_text = items[i].question
            n_q = normalize(q_text)
            # Filtrer doublons exacts ou identiques à la question posée ou au top question
            if n_q in seen_norm_sug or n_q == asked_norm or n_q == top_norm:
                continue
            # Diversité: éviter suggestions quasi identiques (chevauchement tokens > 80%)
            cand_tokens = token_set(q_text)
            too_similar = False
            for existing in suggestions:
                ex_tokens = token_set(existing)
                if ex_tokens:
                    overlap = len(cand_tokens & ex_tokens) / max(1, len(cand_tokens | ex_tokens))
                    if overlap >= 0.8:
                        too_similar = True
                        break
            if too_similar:
                continue
            suggestions.append(q_text)
            seen_norm_sug.add(n_q)
            if len(suggestions) >= 3:
                break
        low_cutoff = 0.48  # Raised cutoff to prevent out-of-domain false positives (e.g. cooking/weather queries)
        if not top_answer or top_answer[1] < low_cutoff:
            return (
                'Aucune réponse précise trouvée. Reformulez ou sélectionnez une suggestion proposée.',
                suggestions[:5],  # déjà diversifiées
                {'mode': method + '-hybrid', 'top_similarity': round(top_answer[1] if top_answer else 0.0,4)}
            )
        return (
            top_answer[0],
            suggestions[:3],  # max 3 affichées
            {'mode': method + '-hybrid', 'top_similarity': round(top_answer[1], 4)}
        )

    # ------------------- Dataset loading -------------------
    def _get_role_dataset_path(self, role: str, base_dir: str) -> Optional[str]:
        cfg = self.role_cfg.get(role)
        if not cfg:
            return None
        # Support per-role environment variable override (e.g. DATASET_ENCADRANT_FILE)
        env_var_name = f"DATASET_{role.upper()}_FILE"
        env_path = os.getenv(env_var_name)
        if env_path:
            resolved = env_path if os.path.isabs(env_path) else os.path.join(base_dir, env_path)
            if os.path.isfile(resolved):
                return resolved

        filename = cfg['file']
        direct = os.path.join(base_dir, filename)
        if os.path.isfile(direct):
            return direct

        custom_datasets_dir = os.getenv("DATASETS_DIR")
        if custom_datasets_dir:
            custom_p = os.path.join(custom_datasets_dir, filename)
            if os.path.isfile(custom_p):
                return custom_p

        candidates = [
            os.path.join(base_dir, 'final 2000', filename),
            os.path.join(base_dir, 'datasets', filename),
        ]
        for cp in candidates:
            if os.path.isfile(cp):
                return cp

        return direct

    def _load_role_dataset(self, role: str, base_dir: str):
        cfg = self.role_cfg.get(role)
        if not cfg:
            return None
        if self._storage_dir is None and base_dir:
            self._storage_dir = os.path.join(base_dir, 'storage')
            os.makedirs(self._storage_dir, exist_ok=True)
            self._load_feedback_file()
        file_path = self._get_role_dataset_path(role, base_dir)
        cache_key = role
        # Cache hit
        cached = self._cache.get(cache_key)
        if cached and file_path and os.path.isfile(file_path) and cached.get('mtime') == os.path.getmtime(file_path):
            return cached
        if not file_path or not os.path.isfile(file_path):
            filename = os.path.basename(file_path) if file_path else cfg.get('file', '')
            logger.warning(f"[CHATBOT_SERVICE] Dataset not mounted or not found for role={role}: {filename}")
            return None
        try:
            df = pd.read_excel(file_path)
        except Exception as e:
            filename = os.path.basename(file_path) if file_path else cfg.get('file', '')
            logger.warning(f"[CHATBOT_SERVICE] Failed reading dataset for role={role} ({filename}): {e}")
            return None
        data_obj = {'df': df, 'mtime': os.path.getmtime(file_path)}
        if role in ['encadrant', 'stagiaire']:
            # Build bilingual items (FR & EN) for all QA roles
            items: List[QAItem] = []
            lower_map = {c.lower(): c for c in df.columns}
            
            # Detect French QA columns
            fr_q_col = next((lower_map[c] for c in ['question_fr', 'questions_fr', 'question_francais'] if c in lower_map), None)
            fr_a_col = next((lower_map[c] for c in ['réponse_fr', 'reponse_fr', 'answer_fr', 'answers_fr'] if c in lower_map), None)
            
            # Detect English QA columns
            en_q_col = next((lower_map[c] for c in ['question_en', 'questions_en', 'question_english'] if c in lower_map), None)
            en_a_col = next((lower_map[c] for c in ['réponse_en', 'reponse_en', 'answer_en', 'answers_en'] if c in lower_map), None)
            
            # Primary fallback if specific FR/EN naming isn't present
            if not fr_q_col and cfg.get('question_col') in df.columns:
                fr_q_col = cfg.get('question_col')
                fr_a_col = cfg.get('answer_col')
                
            qa_pairs = []
            if fr_q_col and fr_a_col:
                qa_pairs.append((fr_q_col, fr_a_col, 'fr'))
            if en_q_col and en_a_col and (en_q_col != fr_q_col):
                qa_pairs.append((en_q_col, en_a_col, 'en'))
                
            seen_qs = set()
            for q_col_name, a_col_name, lang in qa_pairs:
                added_count = 0
                for _, row in df.iterrows():
                    q = str(row.get(q_col_name, '')).strip()
                    a = str(row.get(a_col_name, '')).strip()
                    if not q or not a or q.lower() == 'nan' or a.lower() == 'nan':
                        continue
                    norm_q = normalize(q)
                    kw = str(row.get('Mots_Cles', '') or row.get('mots_cles', '')).strip()
                    if kw and kw.lower() != 'nan':
                        norm_q = (norm_q + ' ' + normalize(kw)).strip()
                    if (norm_q, lang) in seen_qs:
                        continue
                    seen_qs.add((norm_q, lang))
                    items.append(QAItem(question=q, answer=a, norm_q=norm_q, lang=lang))
                    added_count += 1
                logger.info(f"[CHATBOT_SERVICE] Loaded {added_count} {lang.upper()} QA pairs from ({q_col_name}, {a_col_name}) for role={role}")
                
            data_obj['items'] = items
            if not items:
                logger.error(f"[CHATBOT_SERVICE] No QA items loaded for role={role}")
            # Embeddings
            if self._model and items:
                try:
                    emb_cache_path = None
                    meta_cache_path = None
                    if self._storage_dir:
                        emb_cache_path = os.path.join(self._storage_dir, f'emb_cache_{role}.npy')
                        meta_cache_path = os.path.join(self._storage_dir, f'emb_cache_{role}.meta.json')
                    loaded_from_cache = False
                    if emb_cache_path and os.path.isfile(emb_cache_path) and meta_cache_path and os.path.isfile(meta_cache_path):
                        try:
                            with open(meta_cache_path, 'r', encoding='utf-8') as mf:
                                meta_j = json.load(mf)
                            if meta_j.get('mtime') == data_obj['mtime'] and meta_j.get('count') == len(items):
                                import numpy as _np
                                emb = _np.load(emb_cache_path)
                                if emb.shape[0] == len(items):
                                    data_obj['embeddings'] = emb
                                    loaded_from_cache = True
                                    logger.info(f"[CHATBOT_SERVICE] Loaded embeddings from cache for role={role}")
                        except Exception:
                            pass
                    if not loaded_from_cache:
                        questions_norm = [it.norm_q for it in items]
                        emb = self._model.encode(questions_norm)
                        data_obj['embeddings'] = emb
                        if emb_cache_path:
                            try:
                                import numpy as _np
                                _np.save(emb_cache_path, emb)
                                with open(meta_cache_path, 'w', encoding='utf-8') as mf:
                                    json.dump({'mtime': data_obj['mtime'], 'count': len(items)}, mf)
                                logger.info(f"[CHATBOT_SERVICE] Embeddings cached for role={role}")
                            except Exception as e2:
                                logger.warning(f"[CHATBOT_SERVICE] Failed to persist embeddings cache: {e2}")
                except Exception as e:
                    logger.warning(f"[CHATBOT_SERVICE] Embedding build failed: {e}")
        self._cache[cache_key] = data_obj
        logger.info(f"[CHATBOT_SERVICE] Dataset loaded for role={role} (rows={len(df)})")
        return data_obj

    # ------------------- Stats handling -------------------
    def _update_stats(self, role: str, meta: Dict):
        self._stats['total_queries'] += 1
        self._stats['by_role'][role] = self._stats['by_role'].get(role, 0) + 1
        # Moyenne latence
        t = self._stats['total_queries']
        lat = meta.get('latency_ms', 0)
        prev_avg = self._stats['avg_latency_ms']
        self._stats['avg_latency_ms'] = prev_avg + (lat - prev_avg) / t if t > 0 else lat
        # Hit vs low confidence
        mode = meta.get('mode')
        top_sim = meta.get('top_similarity', 0.0)
        if mode in ['embeddings', 'substring', 'keyword'] and top_sim >= 0.30:
            self._stats['hits'] += 1
        elif mode in ['embeddings', 'substring', 'keyword'] and top_sim < 0.30:
            self._stats['low_confidence'] += 1
        # RH specific counting
        if mode in ['rh-employee', 'rh-dept', 'rh-dept-list']:
            self._stats['hits'] += 1
        elif mode in ['rh-none']:
            self._stats['low_confidence'] += 1

    def get_stats(self, role: Optional[str] = None) -> Dict:
        snapshot = dict(self._stats)
        snapshot['avg_latency_ms'] = round(snapshot['avg_latency_ms'], 2)
        if role:
            role_l = role.lower()
            role_queries = snapshot.get('by_role', {}).get(role_l, 0)
            return {
                'role': role_l,
                'queries': role_queries,
                'avg_latency_ms': snapshot['avg_latency_ms']
            }
        return snapshot

    # ------------------- Helpers -------------------
    def _is_greeting(self, q: str) -> bool:
        return q in {'hello','hi','hey','salut','bonjour','bjr','coucou'}

    # -------------- Usage tracking (diversité / anti-répétition) --------------
    def _track_usage(self, role: str, q_norm: str):
        try:
            dq = self._recent_queries.setdefault(role, deque(maxlen=30))
            dq.append(q_norm)
            freq_map = self._freq.setdefault(role, {})
            freq_map[q_norm] = freq_map.get(q_norm, 0) + 1
        except Exception:  # pragma: no cover - silencieux pour ne pas casser ask()
            pass


    def autocomplete(self, role: str, query: str, base_dir: str, limit: int = 6) -> List[str]:
        q_raw = (query or '').strip()
        if len(q_raw) < 2:
            return []

        q_norm = normalize(q_raw)
        results = []
        seen = set()
        r_lower = (role or '').lower()

        if r_lower in ['rh', 'rh-employee', 'rh-dept', 'hr']:
            return []  # Disable dynamic déroulant list for RH role as requested
        else:
            # Stagiaire / Encadrant role: Search QA items
            data = self._load_role_dataset(r_lower, base_dir)
            if data and 'items' in data:
                items: List[QAItem] = data['items']
                for it in items:
                    if q_norm in it.norm_q:
                        q_str = it.question
                        if q_str and q_str not in seen:
                            results.append(q_str)
                            seen.add(q_str)
                            if len(results) >= limit:
                                break

        return results[:limit]


# Helper function (route layer)
service = ChatbotService.instance()

def chatbot_answer(role: str, question: str, base_dir: str) -> Dict:
    return service.ask(role, question, base_dir)
