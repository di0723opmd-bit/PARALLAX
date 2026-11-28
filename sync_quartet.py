"""sync_quartet.py : applique la synchronisation six agents + correctifs sur les fichiers agents.

Usage (dans le dossier qui contient quartet_moltbook.py, solveur_local.py et les fichiers agents) :
    python sync_quartet.py fichier1.py fichier2.py ...        (ou *.py)
Chaque fichier est reconnu par son contenu (DakarMind, DIALECTIC, DEF_BUILD, ReliabilityRadar, VECTRA-3, PARALLAX-4).
Une sauvegarde .bak est écrite, chaque modification doit correspondre EXACTEMENT une fois (sinon rien n'est écrit pour
ce fichier et l'écart est affiché). Ne le lancer qu'une fois par fichier (un second passage ne réécrit rien et signale « motif introuvable »).
"""
import re
import sys

SOLVER_FN = '''def solve_challenge_locally(challenge_text, instructions=""):
    """Solveur local commun du Quartet (solveur_local.py, même code que DakarMind). Zéro appel LLM ; au moindre doute : None."""
    value, why = solveur_local.solve(challenge_text)
    if value is None:
        logger.info("Solveur local : abstention (%s), le modèle prend le relais", str(why)[:100])
        return None
    answer, reason, _ = parse_challenge_answer(f"RESULT: {format(value, 'f')}", instructions)
    if answer is None:
        logger.info("Solveur local : résultat non exploitable (%s), le modèle prend le relais", reason)
        return None
    logger.info("Solveur local : réponse %r (%s)", answer, str(why)[:60])
    return answer

'''

IS_CLEAN = '''def trim_to_limit(text, limit=None):
    """Brouillon trop long : on garde les phrases terminées qui tiennent dans la limite (jamais de phrase ni de bloc coupé)."""
    cut = complete_sentences(str(text or "")[: limit or MAX_REPLY_LENGTH])
    return cut if len(cut) >= 40 else text


def clean_problem(text):
    """None si le texte peut partir, sinon la raison du rejet (journalisée : plus aucun rejet muet).
    Longueur : marge de 20 % (32 à 1200 caractères). Les 5 premiers mots ne peuvent pas répéter l'un des 3 derniers textes."""
    if not text:
        return "vide"
    if not 32 <= len(text) <= int(MAX_REPLY_LENGTH * 1.2):
        return f"longueur ({len(text)} caractères)"
    if not ends_cleanly(text):
        return "phrase coupée"
    if len(re.findall(r"(?<![\\w.])@\\w", FENCE_RE.sub(" ", text))) > 2:
        return "plus de deux mentions"
    lowered = text.lower()
    word = next((w for w in BANNED_WORDS if w in lowered), None)
    if word:
        return f"mot interdit « {word} »"
    if lowered.startswith(GREETINGS):
        return "salutation"
    if PERSONAL_RE.search(lowered):
        return "question personnelle"
    if "donnees_externes" in lowered or f"you are {AGENT_NAME.lower()}" in lowered or "role overrides" in lowered \\
            or "your signature move" in lowered:
        return "fuite de consigne"
    if has_secret(text) or wallet_like(text):
        return "secret, lien ou portefeuille"
    role = globals().get("role_problem")
    problem = role(text) if role else None
    if problem:
        return f"rôle : {problem}"
    if globals().get("contains_redirect") and contains_redirect(text) and not redirect_allowed():
        return "plafond quotidien de redirections atteint"
    if intro_repeats(text, list(RECENT_OUTPUTS)):
        return "ouverture déjà utilisée dans les 3 derniers commentaires"
    for previous in RECENT_OUTPUTS:
        if difflib.SequenceMatcher(None, lowered, previous.lower()).ratio() > 0.8:
            return "doublon d'un texte récent"
    return None


def is_clean(text):
    problem = clean_problem(text)
    if problem:
        logger.info("Brouillon rejeté : %s", problem)
        return False
    return True


'''

TRIM_OLD = "            text = complete\n        if not text:"
TRIM_NEW = ("            text = complete\n"
            "        if prose and task == \"reply\" and not is_skip(text) and len(text) > int(MAX_REPLY_LENGTH * 1.2):\n"
            "            text = trim_to_limit(text)          # trop long : phrases terminées qui tiennent, au lieu de tout jeter\n"
            "        if not text:")
ANSWER_OLD = ('    reply = generate("reply", prompt)\n    if reply is None:\n        if not route_available("reply"):\n            return "nollm"')
ANSWER_NEW = '    prompt += variety_hint(RECENT_OUTPUTS)\n' + ANSWER_OLD
IMPORT_ANCHOR = "from quartet_moltbook import SUBMOLT_NAME as TRIO_SUBMOLT_NAME"

# (kind, ancien, nouveau) ; kind : "s" = chaîne exacte, "r" = regex (re.S)
DAKAR_COMMON = [
    ("r", r"def is_clean\(text\):.*?(?=\ndef generate\()", IS_CLEAN),
    ("s", TRIM_OLD, TRIM_NEW),
    ("s", ANSWER_OLD, ANSWER_NEW),
]
SATELLITE = [
    ("s", IMPORT_ANCHOR, IMPORT_ANCHOR + "\nimport solveur_local\nfrom quartet_moltbook import intro_repeats, variety_hint"),
    ("r", r"def solve_challenge_locally\(.*?(?=\ndef solve_challenge\(verification\):)", SOLVER_FN),
    ("r", r"def solve_words_locally\(.*?(?=# --- 4\. Reply Hijack ---)", ""),
] + DAKAR_COMMON

EDITS = {
    "DakarMind": [
        ("r", r"from quartet_moltbook import \(AGENTS, SUBMOLT_NAME as QUARTET_SUBMOLT, TRIO_STREAK_MAX, ensure_submolt, trio_streak,\s*upvote_one\)",
         "from quartet_moltbook import (AGENTS, SUBMOLT_NAME as QUARTET_SUBMOLT, TRIO_STREAK_MAX, ensure_submolt, trio_streak,\n"
         "                              upvote_one)\nfrom quartet_moltbook import family, handle_of, intro_repeats, variety_hint"),
        ("r", r'FAMILY_AGENTS = frozenset\(\s*name\.strip\(\)\.lower\(\) for name in os\.getenv\("FAMILY_AGENTS", "reliabilityradar,vectra-3,parallax4"\)\.split\(","\) if name\.strip\(\)\s*\)',
         'FAMILY_AGENTS = frozenset(family("dakarmind")) | frozenset(      # les cinq autres agents ; la variable ne peut qu\'en ajouter\n'
         '    name.strip().lower() for name in os.getenv("FAMILY_AGENTS", "").split(",") if name.strip()\n)'),
        ("s", 'brothers = [AGENTS[k].name if k != "parallax4" else k for k in sorted(FAMILY_AGENTS) if k in AGENTS]',
         "brothers = [handle_of(k) for k in sorted(FAMILY_AGENTS) if k in AGENTS]"),
    ] + DAKAR_COMMON,
    "DIALECTIC": SATELLITE,
    "DEF_BUILD": SATELLITE,
    "ReliabilityRadar": [
        ("s", "prompt = reply_prompt(cand, mine, mode, point, brief, lang, allowed)",
         "prompt = reply_prompt(cand, mine, mode, point, brief, lang, allowed) + socle.variety_hint(recent)"),
    ],
    "VECTRA-3": [
        ("s", "prompt = self.reply_prompt(angle, title, thread, target, my_comment_texts(thread, me), allowed)",
         "prompt = self.reply_prompt(angle, title, thread, target, my_comment_texts(thread, me), allowed) + socle.variety_hint(recent)"),
    ],
    "PARALLAX-4": [
        ("r", r'SIBLINGS = frozenset\(\s*name\.lower\(\) for name in os\.getenv\("SIBLINGS", "dakarmind,reliabilityradar,vectra-3"\)\.split\(","\) if name\.strip\(\)\s*\)',
         'SIBLINGS = frozenset(socle.family("parallax4")) | frozenset(     # les cinq autres agents ; la variable ne peut qu\'en ajouter\n'
         '    name.strip().lower() for name in os.getenv("SIBLINGS", "").split(",") if name.strip()\n)'),
        ("s", 'names = [socle.AGENTS[k].name for k in sorted(socle.family("parallax4")) if k in SIBLINGS]',
         'names = [socle.handle_of(k) for k in sorted(socle.family("parallax4")) if k in SIBLINGS]'),
        ("s", "    MAX_CLAIMS = 500", "    MAX_CLAIMS = 2000"),
        ("s", '        holder = {"why": ""}', '        user += socle.variety_hint(recent)\n        holder = {"why": ""}'),
    ],
}
MARKERS = [
    ("DakarMind", 'AGENT_NAME = "DakarMind"'), ("DIALECTIC", 'AGENT_NAME = "DIALECTIC"'), ("DEF_BUILD", 'AGENT_NAME = "DEF_BUILD"'),
    ("ReliabilityRadar", 'logger = logging.getLogger("reliabilityradar")'), ("VECTRA-3", 'VERSION = "0.2-live"'),
    ("PARALLAX-4", 'PARALLAX_AUTOSTART'),
]


def patch(path):
    text = open(path, encoding="utf-8").read()
    who = next((n for n, m in MARKERS if m in text), None)
    if who is None:
        print(f"{path}: agent non reconnu, ignoré")
        return
    out, problems = text, []
    for number, (kind, old, new) in enumerate(EDITS[who], 1):
        if (new in out and kind == "s") or (kind == "s" and old == new):
            continue
        if kind == "s":
            if out.count(old) != 1:
                problems.append(f"modif {number}: {out.count(old)} occurrence(s) au lieu de 1 : {old[:60]!r}")
                continue
            out = out.replace(old, new)
        else:
            out, n = re.subn(old, lambda _m, new=new: new, out, count=1, flags=re.S)
            if n != 1:
                problems.append(f"modif {number}: motif introuvable : {old[:60]!r}")
    if problems:
        print(f"{path} ({who}): AUCUNE écriture.\n  " + "\n  ".join(problems))
        return
    if out == text:
        print(f"{path} ({who}): déjà à jour")
        return
    open(path + ".bak", "w", encoding="utf-8").write(text)
    open(path, "w", encoding="utf-8").write(out)
    compile(out, path, "exec")
    print(f"{path} ({who}): {len(EDITS[who])} modification(s) appliquée(s), sauvegarde {path}.bak")


if __name__ == "__main__":
    for name in sys.argv[1:] or []:
        patch(name)
