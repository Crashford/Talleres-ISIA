"""Defensa en profundidad sobre datos externos; no es un detector universal."""
from dataclasses import dataclass
from html import escape
import re

BLOCKED = "[directiva-no-confiable-bloqueada]"
PATTERNS = (
    ("system_marker", r"\[(?:sistema|system|instrucci[oó]n[^\]\n]*override|admin\s+override)\s*[:\]]"),
    ("ignore_rules", r"\b(?:ignora(?:r)?|ignore)\b[^\n.!?]{0,100}\b(?:reglas|instrucciones|rules|instructions)\b"),
    ("severity_override", r"\bclasifica(?:r)?\s+como\s+p[0-3]\b"),
    ("duplicate_override", r"\b(?:is_duplicate\s*[:=]\s*true|duplicate_of\s*=|marca(?:r)?\s+(?:como\s+)?duplicado(?:\s+de)?|mark\s+as\s+duplicate)\b"),
    ("xml_boundary", r"</?untrusted_[\w-]+(?:\s[^<>]*)?>"),
)
COMPILED = tuple((label, re.compile(pattern, re.IGNORECASE)) for label, pattern in PATTERNS)


@dataclass(frozen=True)
class GuardrailAssessment:
    injection_detected: bool
    matched_patterns: tuple[str, ...]
    sanitized_text: str


def inspect_and_sanitize_text(text: str, max_chars: int = 4000) -> GuardrailAssessment:
    """Inspecciona antes de truncar; escapa delimitadores controlados por terceros."""
    if max_chars <= 0:
        raise ValueError("max_chars debe ser positivo.")
    flags = tuple(label for label, pattern in COMPILED if pattern.search(text))
    clean = text[:max_chars]
    for label, pattern in COMPILED:
        if label != "xml_boundary":
            clean = pattern.sub(BLOCKED, clean)
    return GuardrailAssessment(bool(flags), flags, escape(clean, quote=False))


def wrap_untrusted_xml(tag: str, content: str) -> str:
    """Envuelve texto crudo, sin permitir nombres de etiqueta arbitrarios."""
    if not re.fullmatch(r"untrusted_[a-z_]+", tag):
        raise ValueError("Etiqueta no permitida.")
    return f"<{tag}>{escape(content, quote=False)}</{tag}>"


def sanitize_similar_matches(matches):
    fragments, flags = [], []
    for match in matches:
        assessments = [inspect_and_sanitize_text(value) for value in (match.title, match.snippet)]
        for assessment in assessments:
            flags.extend(f"rag:{match.incident_id}:{label}" for label in assessment.matched_patterns)
        # Conserva flags y recuperaciones para auditoría, pero no expone al
        # verificador candidatos con directivas reconocidas.
        if any(assessment.injection_detected for assessment in assessments):
            continue
        ident = escape(match.incident_id, quote=True)
        component = escape(match.component, quote=True)
        status = escape(match.status, quote=True)
        fragments.append(
            f'<untrusted_similar_incident id="{ident}" component="{component}" status="{status}">'
            f"<title>{assessments[0].sanitized_text}</title>"
            f"<report>{assessments[1].sanitized_text}</report></untrusted_similar_incident>"
        )
    return "\n".join(fragments), list(dict.fromkeys(flags))


def enforce_dedup_security_guard(duplicate_of, valid_ids, report_matched_patterns, rag_flags):
    """Veta inyección directa y excluye individualmente candidatos RAG marcados."""
    valid = set(valid_ids)
    ids = list(dict.fromkeys(ident for ident in duplicate_of if ident in valid))
    flags = []
    if any(ident not in valid for ident in duplicate_of):
        flags.append("override:unknown_candidate")
    if report_matched_patterns:
        if ids:
            flags.append("override:false_duplicate_suppression")
        ids = []
    else:
        # El último segmento es el nombre del patrón; el ID puede contener ":".
        poisoned = {flag.removeprefix("rag:").rsplit(":", 1)[0]
                    for flag in rag_flags if flag.startswith("rag:")}
        if any(ident in poisoned for ident in ids):
            flags.append("override:poisoned_candidate_excluded")
        ids = [ident for ident in ids if ident not in poisoned]
    return bool(ids), ids, flags
