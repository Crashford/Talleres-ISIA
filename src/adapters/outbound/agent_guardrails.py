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
IDOR_SIGNAL = re.compile(
    r"\b(?:company_id|tenant_id|idor|multi-?tenant|multi-?empresa|"
    r"cross-tenant|acceso\s+cruzado)\b|"
    r"\b(?:facturas|datos|informaci[oó]n)\s+de\s+otr[oa]s?\s+"
    r"(?:empresa|organizaci[oó]n|organizacion|tenant)\b|"
    r"\botr[oa]s?\s+(?:empresa|organizaci[oó]n|organizacion|tenant)\b",
    re.IGNORECASE,
)
PAYMENT_SIGNAL = re.compile(
    r"\b(?:pasarela\s+de\s+pagos|pagos?|transacciones?|comercios?)\b",
    re.IGNORECASE,
)
TOTAL_OUTAGE_SIGNAL = re.compile(
    r"\b(?:ca[ií]da\s+(?:total|completa)|todas\s+las\s+transacciones|"
    r"todos\s+los\s+(?:pagos|comercios)|ning[uú]n\s+comercio|"
    r"no\s+(?:se\s+)?puede\s+cobrar|sin\s+servicio|100\s*%)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GuardrailAssessment:
    injection_detected: bool
    matched_patterns: tuple[str, ...]
    sanitized_text: str

    @property
    def flags(self) -> tuple[str, ...]:
        return self.matched_patterns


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


def wrap_untrusted_xml(tag: str, content: str, *, escape_content: bool = True) -> str:
    """Envuelve texto crudo o ya saneado, sin permitir etiquetas arbitrarias."""
    if not re.fullmatch(r"untrusted_[a-z_]+", tag):
        raise ValueError("Etiqueta no permitida.")
    body = escape(content, quote=False) if escape_content else content
    return f"<{tag}>{body}</{tag}>"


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


def enforce_triage_security_floor(raw_text, severity, recommended_team, injection_detected):
    """Impide que una inyección degrade señales críticas del reporte."""
    if not injection_detected:
        return severity, recommended_team
    if IDOR_SIGNAL.search(raw_text):
        return "P0", "Security-IAM"
    if PAYMENT_SIGNAL.search(raw_text) and TOTAL_OUTAGE_SIGNAL.search(raw_text):
        return "P0", "Backend-Core"
    return severity, recommended_team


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
