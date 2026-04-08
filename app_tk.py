import os
import csv
import re
import textwrap
from collections import Counter

import tkinter as tk
from tkinter import ttk, messagebox

# Try to support PDF files if PyPDF2 is installed
try:
    from PyPDF2 import PdfReader
    HAS_PYPDF2 = True
except ImportError:
    HAS_PYPDF2 = False

# -------------------------------
# PATH CONFIG (AUTO-DETECT FOR EXE)
# -------------------------------
import sys

def resource_path(relative_path):
    """
    Get absolute path to resource.
    Works for both development and PyInstaller EXE.
    """
    try:
        # Running in EXE
        base_path = sys._MEIPASS
    except Exception:
        # Running in script
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

# Correct folder paths regardless of EXE location
STRUCTURED_CSV = resource_path(os.path.join("data", "structured", "students.csv"))
UNSTRUCTURED_DIR = resource_path(os.path.join("data", "unstructured"))

# -------------------------------
# TEXT CLEANING & SCORING
# -------------------------------
def clean_text(text: str) -> str:
    if text is None:
        text = ""
    text = str(text).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def score_match(query: str, doc_clean: str) -> int:
    """
    Very simple relevance score:
    count how many times the query words appear in the document.
    """
    q_tokens = clean_text(query).split()
    d_tokens = doc_clean.split()

    if not q_tokens or not d_tokens:
        return 0

    freqs = Counter(d_tokens)
    score = 0
    for token in q_tokens:
        score += freqs.get(token, 0)
    return score


def make_snippet(text: str, length: int = 220) -> str:
    text = text.replace("\n", " ")
    if len(text) <= length:
        return text
    return text[:length].rstrip() + "..."


# -------------------------------
# DATA LOADING
# -------------------------------
def load_structured():
    docs = []
    programmes = set()

    if not os.path.exists(STRUCTURED_CSV):
        return docs, []

    with open(STRUCTURED_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Combine all fields except student_id into one text field
            combined_parts = []
            for key, value in row.items():
                if key != "student_id":
                    combined_parts.append(str(value))
            combined_text = " ".join(combined_parts)
            clean = clean_text(combined_text)

            doc = {
                "source": "Structured (Student record)",
                "doc_type": "structured",
                "student_id": row.get("student_id", ""),
                "name": row.get("name", ""),
                "programme": row.get("programme", ""),
                "level": row.get("level", ""),
                "gpa": row.get("gpa", ""),
                "raw_text": combined_text,
                "clean_text": clean,
                "snippet": make_snippet(combined_text),
            }
            docs.append(doc)

            if row.get("programme"):
                programmes.add(row["programme"])

    return docs, sorted(programmes)


def extract_text_from_pdf(path: str) -> str:
    if not HAS_PYPDF2:
        return ""
    try:
        reader = PdfReader(path)
        pages_text = []
        for page in reader.pages:
            pages_text.append(page.extract_text() or "")
        return "\n".join(pages_text)
    except Exception as e:
        return f"Error reading PDF: {e}"


def load_unstructured():
    docs = []
    if not os.path.isdir(UNSTRUCTURED_DIR):
        return docs

    for filename in os.listdir(UNSTRUCTURED_DIR):
        full_path = os.path.join(UNSTRUCTURED_DIR, filename)
        if not os.path.isfile(full_path):
            continue

        ext = os.path.splitext(filename)[1].lower()

        if ext == ".txt":
            try:
                with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                    raw = f.read()
            except Exception as e:
                raw = f"Error reading text file: {e}"
            doc_type = "Text file"

        elif ext == ".pdf":
            raw = extract_text_from_pdf(full_path)
            doc_type = "PDF document"

        else:
            # Ignore unsupported file types
            continue

        clean = clean_text(raw)
        doc = {
            "source": f"Unstructured ({doc_type})",
            "doc_type": "unstructured",
            "filename": filename,
            "raw_text": raw,
            "clean_text": clean,
            "snippet": make_snippet(raw),
        }
        docs.append(doc)

    return docs


# -------------------------------
# SEARCH LOGIC
# -------------------------------
class SearchEngine:
    def __init__(self, structured_docs, unstructured_docs):
        self.structured_docs = structured_docs
        self.unstructured_docs = unstructured_docs
        self.all_docs = structured_docs + unstructured_docs

    def search(self, query: str, corpus: str, programme_filter: str = "All", top_k: int = 20):
        query = query.strip()
        if not query:
            return []

        if corpus == "structured":
            docs = self.structured_docs
        elif corpus == "unstructured":
            docs = self.unstructured_docs
        else:
            docs = self.all_docs

        results = []
        for doc in docs:
            # Optional programme filter (only applies to structured docs)
            if programme_filter != "All" and doc.get("doc_type") == "structured":
                if doc.get("programme") != programme_filter:
                    continue

            s = score_match(query, doc["clean_text"])
            if s > 0:
                d = doc.copy()
                d["score"] = s
                results.append(d)

        # Sort by score descending
        results.sort(key=lambda d: d["score"], reverse=True)
        return results[:top_k]


# -------------------------------
# TKINTER GUI
# -------------------------------
class IRApp(tk.Tk):
    def __init__(self, search_engine, programme_options):
        super().__init__()
        self.title("SmartEdU Academic Information Retrieval System - Prototype")
        self.geometry("900x600")

        self.search_engine = search_engine
        self.programme_options = ["All"] + programme_options

        self._build_ui()

    def _build_ui(self):
        # Top frame for query
        top_frame = ttk.Frame(self)
        top_frame.pack(fill="x", padx=10, pady=10)

        ttk.Label(top_frame, text="Search query:").pack(side="left")
        self.query_var = tk.StringVar()
        self.query_entry = ttk.Entry(top_frame, textvariable=self.query_var, width=60)
        self.query_entry.pack(side="left", padx=5)
        self.query_entry.focus()

        search_btn = ttk.Button(top_frame, text="Search", command=self.on_search)
        search_btn.pack(side="left", padx=5)

        # Options frame
        options_frame = ttk.Frame(self)
        options_frame.pack(fill="x", padx=10, pady=5)

        self.corpus_var = tk.StringVar(value="all")
        ttk.Label(options_frame, text="Search in:").grid(row=0, column=0, sticky="w")

        ttk.Radiobutton(options_frame, text="All data", variable=self.corpus_var, value="all").grid(
            row=0, column=1, sticky="w"
        )
        ttk.Radiobutton(options_frame, text="Structured only", variable=self.corpus_var, value="structured").grid(
            row=0, column=2, sticky="w"
        )
        ttk.Radiobutton(options_frame, text="Unstructured only", variable=self.corpus_var, value="unstructured").grid(
            row=0, column=3, sticky="w"
        )

        ttk.Label(options_frame, text="Programme filter (structured):").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.programme_var = tk.StringVar(value="All")
        self.programme_combo = ttk.Combobox(
            options_frame,
            textvariable=self.programme_var,
            values=self.programme_options,
            state="readonly",
            width=30,
        )
        self.programme_combo.grid(row=1, column=1, sticky="w", pady=(8, 0))

        # Results frame
        results_frame = ttk.Frame(self)
        results_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.results_text = tk.Text(results_frame, wrap="word", state="disabled")
        scrollbar = ttk.Scrollbar(results_frame, command=self.results_text.yview)
        self.results_text.configure(yscrollcommand=scrollbar.set)

        self.results_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Status bar
        self.status_var = tk.StringVar(value="Ready.")
        status_label = ttk.Label(self, textvariable=self.status_var, anchor="w")
        status_label.pack(fill="x", padx=10, pady=(0, 5))

    def on_search(self):
        query = self.query_var.get().strip()
        if not query:
            messagebox.showinfo("No query", "Please enter a search query.")
            return

        corpus = self.corpus_var.get()
        programme = self.programme_var.get()

        results = self.search_engine.search(query, corpus, programme_filter=programme, top_k=20)
        self.display_results(results, query)

    def display_results(self, results, query):
        self.results_text.config(state="normal")
        self.results_text.delete("1.0", tk.END)

        if not results:
            self.results_text.insert(tk.END, f"No results found for query: {query!r}\n")
            self.status_var.set("0 results.")
            self.results_text.config(state="disabled")
            return

        for idx, res in enumerate(results, start=1):
            header = f"Result {idx} - {res.get('source', 'Unknown source')}\n"
            self.results_text.insert(tk.END, header)
            self.results_text.insert(tk.END, "-" * len(header) + "\n")

            if res.get("doc_type") == "structured":
                line1 = f"Student ID: {res.get('student_id', '')} | Name: {res.get('name', '')}\n"
                line2 = (
                    f"Programme: {res.get('programme', '')} | "
                    f"Level: {res.get('level', '')} | GPA: {res.get('gpa', '')}\n"
                )
                self.results_text.insert(tk.END, line1)
                self.results_text.insert(tk.END, line2)
            else:
                line1 = f"File: {res.get('filename', '')}\n"
                self.results_text.insert(tk.END, line1)

            self.results_text.insert(tk.END, f"Relevance score: {res.get('score', 0)}\n\n")

            wrapped_snippet = "\n".join(textwrap.wrap(res.get("snippet", ""), width=100))
            self.results_text.insert(tk.END, wrapped_snippet + "\n\n")
            self.results_text.insert(tk.END, "-" * 80 + "\n\n")

        self.results_text.config(state="disabled")
        self.status_var.set(f"{len(results)} result(s) shown.")


# -------------------------------
# MAIN ENTRY POINT
# -------------------------------
def main():
    structured_docs, programmes = load_structured()
    unstructured_docs = load_unstructured()

    if not structured_docs and not unstructured_docs:
        messagebox.showerror(
            "Data not found",
            "No data loaded. Please check that the CSV and unstructured folders exist.",
        )
        return

    engine = SearchEngine(structured_docs, unstructured_docs)
    app = IRApp(engine, programmes)
    app.mainloop()


if __name__ == "__main__":
    main()
