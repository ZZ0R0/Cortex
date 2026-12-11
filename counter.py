import os
import sys
from transformers import AutoTokenizer

# -------------------------------------------------------------------
# Blacklist des dossiers et fichiers à ignorer (code poubelle / builds)
# -------------------------------------------------------------------
BLACKLIST_DIRS = {
    # Control de version & IDE
    ".git", ".svn", ".hg", ".vscode", ".idea", ".fleet",
    # Environments virtuels Python
    "venv", ".venv", "env", ".env", "virtualenv", "__pycache__", ".pytest_cache", ".mypy_cache",
    # JS / Node / Web
    "node_modules", "bower_components", ".next", ".nuxt", "dist", "build", "out",
    # Rust / C / C++ / Systems
    "target", "bin", "obj", ".cargo", "cmake-build-debug", "cmake-build-release",
    # Divers / Logs / Cache
    "logs", "tmp", "temp", ".cache", "coverage", ".obsidian", "data"
}

BLACKLIST_EXTENSIONS = {
    # Binaires & Exécutables
    ".exe", ".bin", ".dll", ".so", ".dylib", ".o", ".a", ".pyc", ".pyd",
    # Archives
    ".zip", ".tar", ".gz", ".7z", ".rar", ".bz2",
    # Medias
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".mp4", ".mp3", ".pdf",
    # Bases de données & modèles lourds
    ".db", ".sqlite", ".sqlite3", ".gguf", ".bin", ".safetensors", ".onnx", ".pt", ".pth",
    # Verification Git
    ".lock"
}

# Extension de fichiers de code / config légitimes à analyser
ALLOWED_EXTENSIONS = {
    ".rs"
}

def is_blacklisted(path, name, is_dir=False):
    if is_dir:
        return name in BLACKLIST_DIRS
    ext = os.path.splitext(name)[1].lower()
    if ext in BLACKLIST_EXTENSIONS:
        return True
    # Si le fichier n'a pas une extension textuelle/code reconnue, on l'ignore
    if ext not in ALLOWED_EXTENSIONS and name != "Dockerfile":
        return True
    return False

def analyze_repository(repo_path):
    print("Chargement du tokenizer Qwen 2.5 Coder...")
    # On utilise le tokenizer léger directement depuis HF (pas besoin de télécharger tout le modèle)
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-Coder-14B-Instruct")
    
    total_tokens = 0
    total_files = 0
    file_stats = []

    print(f"Analyse de : {os.path.abspath(repo_path)}\n")

    for root, dirs, files in os.walk(repo_path):
        # Filtrer les dossiers blacklistés à la volée (évite de descendre dedans)
        dirs[:] = [d for d in dirs if not is_blacklisted(os.path.join(root, d), d, is_dir=True)]

        for file in files:
            file_path = os.path.join(root, file)
            if is_blacklisted(file_path, file, is_dir=False):
                continue

            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    if not content.strip():
                        continue
                    
                    tokens = len(tokenizer.encode(content))
                    total_tokens += tokens
                    total_files += 1
                    file_stats.append((tokens, file_path))
            except Exception as e:
                print(f"Erreur lors de la lecture de {file_path}: {e}")

    # Tri des fichiers du plus gourmand au moins gourmand
    file_stats.sort(key=lambda x: x[0], reverse=True)

    print("=" * 60)
    print(f"TOP 10 DES FICHIERS LES PLUS LOURDS EN TOKENS :")
    print("=" * 60)
    for tokens, path in file_stats[:10]:
        rel_path = os.path.relpath(path, repo_path)
        print(f"{tokens:>8} tokens  -->  {rel_path}")

    print("\n" + "=" * 60)
    print(f"RÉSUMÉ GLOBAL du REPO :")
    print(f"Fichiers analysés : {total_files}")
    print(f"Total Tokens      : {total_tokens:,} tokens")
    print("=" * 60)

    # Ratio vis-à-vis de la fenêtre de 32k
    if total_tokens <= 32768:
        print("✅ Le projet entier tient dans votre fenêtre de contexte de 32k tokens !")
    else:
        depassement = total_tokens - 32768
        print(f"⚠️ Le projet dépasse la fenêtre de 32k de {depassement:,} tokens.")
        print("   Utilisez les agents (Roo Code/Aider) qui chargeront uniquement les fichiers nécessaires.")

if __name__ == "__main__":
    target_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    analyze_repository(target_dir)
