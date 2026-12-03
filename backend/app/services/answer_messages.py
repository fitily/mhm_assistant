"""Localized fallback messages used by chat answer generators."""

# Réponse générée dans une autre langue que le malagasy demandé : on montre les extraits plutôt que de la traduire.
DOCS_LANGUAGE_FALLBACK = ("Tsy afaka namorona valiny mazava amin'ny teny malagasy aho amin'izao fotoana izao. "
                          "Ireto ny ampahany mifandraika amin'izany ao amin'ny antontan-taratasy:")
# Introduit le texte malagasy repris tel quel du document.
DOCS_MALAGASY_LEAD = "Araka ny antontan-taratasy Quality Metrics (QM):"
NO_DOC = {
    "fr": ("Je ne trouve pas cette information dans les documents Quality Metrics (QM) disponibles. "
           "Ma base documentaire ne contient que ces documents."),
    "en": ("I cannot find this information in the available Quality Metrics (QM) documents. "
           "My document base contains only these documents."),
    "mg": ("Tsy hitako ao amin'ireo antontan-taratasy Quality Metrics (QM) misy izany. "
           "Ireo antontan-taratasy ireo ihany no ao amin'ny tahirin-kevitro."),
}
DOCS_DOWN = {
    "fr": "La base documentaire n'est pas disponible pour le moment.",
    "en": "The document base is not available at the moment.",
    "mg": "Tsy misy amin'izao fotoana izao ny tahirin-kevitra.",
}
ANALYSIS_DOWN = {
    "fr": "L'analyse n'est pas disponible pour le moment.",
    "en": "The analysis is not available at the moment.",
    "mg": "Tsy misy amin'izao fotoana izao ny fanadihadiana.",
}
OUT_OF_RANGE = {
    "fr": "La période demandée est en dehors de la plage de données disponible.",
    "en": "The requested period is outside the available data range.",
    "mg": "Any ivelan'ny fe-potoana misy ny angona ny vanim-potoana nangatahana.",
}
NO_RESULT = {
    "fr": "Aucun résultat.",
    "en": "No results.",
    "mg": "Tsy misy valiny.",
}
LLM_DOWN = {
    "fr": "Le modèle de langage n'est pas disponible pour le moment. Réessayez dans un instant.",
    "en": "The language model is not available at the moment. Please try again shortly.",
    "mg": "Tsy misy amin'izao fotoana izao ny maodely fiteny. Andramo indray afaka kelikely.",
}
LLM_TIMEOUT = {
    "fr": "Le délai d’attente de l’IA a été dépassé.",
    "en": "The AI request timed out.",
    "mg": "Nihoatra ny fe-potoana fiandrasana ny fangatahana tamin'ny IA.",
}
ANALYSIS_ERROR = {
    "fr": "L'analyse a échoué. Aucun chiffre n'a été calculé.",
    "en": "The analysis failed. No figures were calculated.",
    "mg": "Tsy nahomby ny fanadihadiana. Tsy nisy tarehimarika voakajy.",
}
NO_VALUE = {
    "fr": "Aucune valeur numérique n'est disponible.",
    "en": "No numeric value is available.",
    "mg": "Tsy misy sanda isa azo ampiasaina.",
}
SINGLE_VALUE = {
    "fr": "Le nombre correspondant est {value}.",
    "en": "The matching number is {value}.",
    "mg": "Izao ny isa mifanaraka amin'izany: {value}.",
}
RESULTS_CALCULATED = {
    "fr": "Voici les résultats calculés.",
    "en": "Here are the calculated results.",
    "mg": "Ireto ny valin'ny kajy.",
}
# Refus selon le rôle : un médecin n'a ni les statistiques ni les dashboards. (« DOCS » est ouvert aux deux rôles : ce
# message n'est plus atteint tant que domain/permissions.py ne le restreint pas à nouveau.)
MODE_FORBIDDEN = {
    "SQL": {
        "fr": ("Les statistiques ne sont pas disponibles pour votre profil (médecin). "
               "Je peux répondre à vos questions de Quality Metrics (QM) à partir des documents QM. "
               "Pour obtenir des chiffres, contactez un administrateur."),
        "en": ("Statistics are not available for your profile (doctor). "
               "I can answer your questions about Quality Metrics (QM) using the QM documents. "
               "To get figures, please contact an administrator."),
        "mg": ("Raha te hahafantatra mikasika ny antontan'isa ianao dia mifandraisa. "
               "amin'ny mpitantana. Afaka mamaly fanontaniana mikasika"
               "ny Quality Metrics (QM) kosa anefa aho."),
    },
    "DOCS": {
        "fr": ("Les questions sur les documents Quality Metrics (QM) ne sont pas disponibles pour "
               "votre profil (administrateur). Je peux répondre aux questions statistiques sur "
               "les patients, consultations, sorties et diagnostics."),
        "en": ("Questions about the Quality Metrics (QM) documents are not available for your profile "
               "(administrator). I can answer statistical questions about patients, "
               "consultations, discharges and diagnoses."),
        "mg": ("Tsy azo ampiasaina amin'ny mombamomba anao (mpitantana) ny fanontaniana "
               "momba ny antontan-taratasy Quality Metrics (QM). Afaka mamaly fanontaniana "
               "momba ny antontan'isa ny marary, ny fizahana, ny fivoahana ary ny aretina aho."),
    },
}
MODE_FORBIDDEN["DASHBOARD"] = {
    "fr": ("Les tableaux de bord ne sont pas disponibles pour votre profil (médecin). "
           "Je peux répondre à vos questions concernant Quality Metrics (QM) à partir des documents QM. "
           "Pour consulter un tableau de bord, contactez un administrateur."),
    "en": ("Dashboards are not available for your profile (doctor). "
           "I can answer your questions about Quality Metrics (QM) using the QM documents. "
           "To view a dashboard, please contact an administrator."),
    "mg": ("Mifandraisa amin'ny mpitantana (administrateurs) raha te hahafantatra "
           "mikasika ny dashboard ianao."
           "Afaka mamaly ny fanontanianao mikasika ny Quality Metrics (QM) kosa anefa aho."),
}
ACCESS_DENIED = {
    "fr": "Accès refusé pour votre profil.",
    "en": "Access denied for your profile.",
    "mg": "Miala tsiny indrindra, tsy manana fahafahana (accès) amin'ny io ianao.",
}
