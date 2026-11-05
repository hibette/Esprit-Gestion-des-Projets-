import os
import json
from pathlib import Path
from dotenv import load_dotenv
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader, StorageContext, Document
from llama_index.vector_stores.faiss import FaissVectorStore
from llama_index.llms.mistralai import MistralAI
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
import pandas as pd
import logging
from typing import List, Union, Optional
import time
import faiss
import numpy as np
import traceback
import re

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class Chatbot:
    _index_cache = {}  # Cache: dataset_path -> (index, faiss_index)
    def __init__(self, dataset_path="Classeur2.xlsx", persist_dir: str = "storage"):
        """
        Initialize the Chatbot with optional dataset path and persistence directory.
        """
        self.dataset_path = dataset_path
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        
        # Paths for persistent storage
        self.faiss_index_path = self.persist_dir / "faiss_index"
        self.vector_store_path = self.persist_dir / "vector_store.json"
        self.dataset_hash_path = self.persist_dir / "dataset_hash.txt"
        
        # Track if index exists and is loaded
        self.index_exists = (self.faiss_index_path.exists() and self.vector_store_path.exists())
        
        logger.info(f"Storage directory: {self.persist_dir.absolute()}")
        logger.info(f"FAISS index exists: {self.faiss_index_path.exists()}")
        logger.info(f"Vector store exists: {self.vector_store_path.exists()}")
        
        self._initialize_components()
        self._load_or_create_index()

    def _get_dataset_hash(self) -> str:
        """Generate a hash of the dataset file for change detection."""
        import hashlib
        if not os.path.exists(self.dataset_path):
            logger.warning(f"Dataset file not found at {self.dataset_path}")
            return ""
        
        try:
            hasher = hashlib.sha256()
            with open(self.dataset_path, 'rb') as f:
                buf = f.read()
                hasher.update(buf)
            return hasher.hexdigest()
        except Exception as e:
            logger.error(f"Failed to compute dataset hash: {e}")
            return ""
   
    def _has_dataset_changed(self) -> bool:
        """Check if the dataset has changed since the last run."""
        if not self.index_exists:
            return True
            
        if not self.dataset_hash_path.exists():
            return False
            
        current_hash = self._get_dataset_hash()
        if not current_hash:
            return False
            
        try:
            with open(self.dataset_hash_path, 'r') as f:
                saved_hash = f.read().strip()
            return current_hash != saved_hash
        except Exception as e:
            return False

    def _initialize_components(self):   
        try:
            # Load environment variables
            load_dotenv()
            # Initialize local embedding model
            logger.info("Loading local embedding model...")
            self.embed_model = HuggingFaceEmbedding(
                model_name="sentence-transformers/all-MiniLM-L6-v2"
            )
        except Exception as e:
            logger.error(f"Failed to initialize components: {str(e)}")
            self.embed_model = HuggingFaceEmbedding(
                model_name="sentence-transformers/all-MiniLM-L6-v2"
            )

    def _setup_faiss_index(self):
        """Set up the FAISS index for local vector storage."""
        try:
            self.dimension = 384
            logger.info("Creating FAISS index...")
            self.faiss_index = faiss.IndexFlatL2(self.dimension)
            self.vector_store = FaissVectorStore(faiss_index=self.faiss_index)
            logger.info("FAISS index created successfully")
        except Exception as e:
            logger.error(f"Failed to set up FAISS index: {str(e)}")
            raise

    def _save_faiss_index(self):
        """Save the FAISS index to disk."""
        try:
            logger.info("Saving FAISS index...")
            faiss.write_index(self.faiss_index, str(self.faiss_index_path))
            
            vector_store_dict = {
                'faiss_index_path': str(self.faiss_index_path.absolute())
            }
            with open(self.vector_store_path, 'w') as f:
                json.dump(vector_store_dict, f)
                
            logger.info("FAISS index saved successfully")
        except Exception as e:
            logger.error(f"Failed to save FAISS index: {str(e)}")
            raise

    def _load_faiss_index(self) -> bool:
        """Load the FAISS index from disk."""
        try:
            if not self.faiss_index_path.exists() or not self.vector_store_path.exists():
                return False
                
            logger.info(f"Loading FAISS index from {self.faiss_index_path}")
            
            self.faiss_index = faiss.read_index(str(self.faiss_index_path))
            logger.info(f"FAISS index loaded with {self.faiss_index.ntotal} vectors")
            
            self.vector_store = FaissVectorStore(faiss_index=self.faiss_index)
            
            logger.info("FAISS index loaded successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to load FAISS index: {str(e)}")
            return False

    def _setup_index(self):
        """Set up the vector store and return the index."""
        try:
            storage_context = StorageContext.from_defaults(
                vector_store=self.vector_store
            )
            return VectorStoreIndex([], storage_context=storage_context, embed_model=self.embed_model)
        except Exception as e:
            logger.error(f"Failed to set up vector index: {str(e)}")
            raise

    def _load_or_create_index(self):
        """Load existing index or create a new one if needed. Only rebuild if dataset changed or index missing."""
        # Check if index exists and dataset unchanged
        index_loaded = False
        if self.faiss_index_path.exists() and self.vector_store_path.exists() and not self._has_dataset_changed():
            logger.info("Loading existing FAISS index and vector store (no dataset change detected)")
            if self._load_faiss_index():
                self.index = self._setup_index()
                index_loaded = True
                logger.info("Loaded FAISS index from disk.")
        if not index_loaded:
            logger.info("Rebuilding FAISS index from dataset (new or changed dataset)")
            self._setup_faiss_index()
            self.index = self._setup_index()
            if os.path.exists(self.dataset_path):
                result = self._load_dataset()
                logger.info(f"Dataset loading result: {result}")
                if "Successfully" in str(result):
                    self._save_faiss_index()
                    self._save_dataset_hash()
                    logger.info("Index and hash saved after loading dataset")

    def _save_dataset_hash(self):
        """Save the current dataset hash to a file."""
        current_hash = self._get_dataset_hash()
        if current_hash:
            with open(self.dataset_hash_path, 'w') as f:
                f.write(current_hash)

    def _load_dataset(self, max_retries: int = 3):
        """Load the dataset into the knowledge base with retry logic."""
        for attempt in range(max_retries):
            try:
                if not os.path.exists(self.dataset_path):
                    return "Dataset file not found"
                    
                logger.info(f"Loading dataset from {self.dataset_path} (Attempt {attempt + 1}/{max_retries})")
                result = self.add_to_knowledge_base(self.dataset_path)
                return result
                
            except Exception as e:
                if attempt == max_retries - 1:
                    return f"Failed to load dataset after {max_retries} attempts: {str(e)}"
                time.sleep(1)
        return "Failed to load dataset"

    def add_to_knowledge_base(self, file_path: str):
        """
        Add documents to the knowledge base. Supports flexible Excel columns.
        """
        try:
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"File not found: {file_path}")


            if file_path.lower().endswith(('.xlsx', '.xls')):
                logger.info(f"Processing Excel file: {file_path}")
                df = pd.read_excel(file_path)
                logger.info(f"Loaded DataFrame shape: {df.shape}, columns: {list(df.columns)}")

                if df.empty:
                    logger.warning(f"Excel file {file_path} loaded but DataFrame is empty. Columns: {list(df.columns)}")
                    return "Excel file is empty"

                documents = []
                # Prefer Q&A if present, else utterance/intent, else all columns
                if 'Question_FR' in df.columns and 'Réponse_FR' in df.columns:
                    for idx, row in df.iterrows():
                        q = str(row['Question_FR'])
                        a = str(row['Réponse_FR'])
                        content = f"Q: {q}\nA: {a}"
                        documents.append(Document(text=content, metadata={"source": file_path, "row": idx}))
                elif 'utterance' in df.columns and 'intent' in df.columns:
                    for idx, row in df.iterrows():
                        utter = str(row['utterance'])
                        intent = str(row['intent'])
                        content = f"Utterance: {utter}\nIntent: {intent}"
                        documents.append(Document(text=content, metadata={"source": file_path, "row": idx}))
                else:
                    for idx, row in enumerate(df.itertuples(index=False, name=None)):
                        content_parts = []
                        for col, val in zip(df.columns, row):
                            if pd.notna(val):
                                content_parts.append(f"{col}: {val}")
                        content = "\n".join(content_parts)
                        documents.append(Document(text=content, metadata={"source": file_path, "row": idx}))

                for doc in documents:
                    self.index.insert(doc)

                self.index.storage_context.persist()
                return f"Successfully added {len(documents)} rows from Excel file"

            else:
                documents = SimpleDirectoryReader(input_files=[file_path]).load_data()
                for doc in documents:
                    self.index.insert(doc)
                self.index.storage_context.persist()
                return f"Successfully added {len(documents)} documents"

        except Exception as e:
            return f"Error adding to knowledge base: {str(e)}"

    def _parse_customer_query(self, text):
        """Parse and extract the utterance from the raw data."""
        try:
            # Simple regex to extract the utterance part
            utterance_match = re.search(r'utterance[^:]*:\s*"([^"]+)"', text, re.IGNORECASE)
            if utterance_match:
                return utterance_match.group(1)
            
            # Fallback: look for any quoted text
            quote_match = re.search(r'"([^"]+)"', text)
            if quote_match:
                return quote_match.group(1)
                
            return "I found some information that might help you."
            
        except Exception as e:
            logger.error(f"Error parsing query: {e}")
            return "I have information that could be relevant to your question."

    def query_knowledge_base(self, query: str, similarity_top_k: int = 3, dataset_path: str = None):
        """
        Query the knowledge base with clean, conversational responses.
        """
        try:
            # Use cached index for each dataset_path
            if dataset_path and dataset_path != self.dataset_path:
                self.dataset_path = dataset_path
                if dataset_path in Chatbot._index_cache:
                    self.index, self.faiss_index = Chatbot._index_cache[dataset_path]
                else:
                    self._load_or_create_index()
                    Chatbot._index_cache[dataset_path] = (self.index, self.faiss_index)

            # Recherche Q&R dans un fichier Excel Q&A (ex: dataset_2025_encadrants_5000.xlsx)
            if self.dataset_path.lower().endswith(('.xlsx', '.xls')):
                try:
                    import pandas as pd
                    from difflib import SequenceMatcher
                    df = pd.read_excel(self.dataset_path)
                    # Vérifier si c'est un format Q&R (Question_FR, Réponse_FR)
                    if 'Question_FR' in df.columns and 'Réponse_FR' in df.columns:
                        # Chercher la question la plus similaire
                        def similarity(a, b):
                            return SequenceMatcher(None, a.lower(), b.lower()).ratio()
                        best_score = 0
                        best_answer = None
                        for idx, row in df.iterrows():
                            q = str(row['Question_FR'])
                            score = similarity(query, q)
                            if score > best_score:
                                best_score = score
                                best_answer = row['Réponse_FR']
                        if best_score > 0.6 and best_answer:
                            return str(best_answer)
                        else:
                            return "Je n'ai pas trouvé de réponse précise à votre question dans la base des encadrants."
                    # Sinon, fallback sur l'ancien comportement (recherche de champs)
                    # ...existing code for col_map and champ search (if needed)...
                except Exception as e:
                    logger.error(f"Recherche Excel Q&R échouée: {e}")
                    # On continue avec la recherche vectorielle si besoin

            # Check if we have a valid index
            if not hasattr(self, 'index') or self.index is None:
                return "I'm still getting ready. Please try again in a moment."

            # Check if we have data
            if not hasattr(self, 'faiss_index') or self.faiss_index.ntotal == 0:
                return "I don't have any information in my knowledge base yet."

            logger.info(f"Querying: {query}")

            # Use direct retrieval (vectoriel)
            try:
                retriever = self.index.as_retriever(similarity_top_k=similarity_top_k)
                results = retriever.retrieve(query)

                if results and len(results) > 0:
                    # Extract the most relevant result
                    best_result = results[0]
                    result_text = getattr(best_result, 'text', '')

                    # Extract the customer utterance
                    customer_utterance = self._parse_customer_query(result_text)

                    # Generate a natural response based on the query type
                    query_lower = query.lower()

                    if any(word in query_lower for word in ['forgot', 'password', 'reset', 'lost']):
                        return "If you've forgotten your password, you can usually reset it by clicking the 'Forgot Password' link on the login page. You'll receive an email with instructions to create a new password."

                    elif any(word in query_lower for word in ['account', 'create', 'register', 'sign up']):
                        return "To create an account, you'll need to provide some basic information like your email address and create a password. The process is usually quick and straightforward."

                    elif any(word in query_lower for word in ['login', 'sign in', 'access']):
                        return "You can login using your email address and password. If you're having trouble, make sure you're using the correct credentials and check your internet connection."

                    else:
                        # Generic response for other queries
                        return f"Based on similar questions I've seen, here's what I can tell you: {customer_utterance}"

                else:
                    return "I couldn't find specific information for your question. Could you try asking in a different way or provide more details?"

            except Exception as retrieval_error:
                logger.error(f"Retrieval error: {retrieval_error}")
                return "I'm having trouble accessing the information right now. Please try again in a moment."

        except Exception as e:
            logger.error(f"Query error: {str(e)}")
            return "Sorry, I encountered an error while processing your question. Please try again."

    def ask(self, question: str):
        """
        Ask a general question.
        """
        try:
            # Simple responses for general questions
            question_lower = question.lower()
            
            if any(word in question_lower for word in ['hello', 'hi', 'hey']):
                return "Hello! How can I help you today?"
            
            elif any(word in question_lower for word in ['help', 'support']):
                return "I'm here to help you with account-related questions, password issues, and general support. What do you need help with?"
            
            elif any(word in question_lower for word in ['thank', 'thanks']):
                return "You're welcome! Is there anything else I can help you with?"
            
            elif any(word in question_lower for word in ['who are you', 'what are you']):
                return "I'm a customer service chatbot designed to help you with account and support questions."
            
            else:
                return "I'm not sure how to answer that. I'm best at helping with account-related questions and support issues."
            
        except Exception as e:
            return "I had trouble understanding that question. Could you rephrase it?"