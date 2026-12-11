"""Motifs de routage, listes de mots par langue et textes de réponse fixes (FR/EN/MG)."""
from __future__ import annotations

import re

_FOLLOWUP = re.compile(
    r"^\W*(?:et|and|also|aussi|pourquoi|why|que veut dire|"
    r"what does (?:that|this|it|the result|the answer) mean|what about|"
    r"non[, ]|mais|mais alors|ça|cela|it|that|those|them)\b", re.I)
_FRAGMENT = re.compile(
    r"^\W*(?:les?|la|des|ceux?|celles?|cette|celui|celle|same|those|them|it|that|"
    r"oui|yes|femmes?|women|hommes?|men|garçons?|boys?|filles?|girls?)\b", re.I)
MAX_FRAGMENT_WORDS = 5
_CORRECTION_OR_EXPLANATION = re.compile(
    r"\b(?:que veut dire|que signifie|qu'est-ce que ça veut dire|what does .+ mean|"
    r"pourquoi|why|non[, ]+j['’]ai demandé|that is not what i asked)\b", re.I)
_IDENTITY = re.compile(
    r"\b(?:qui es[- ]tu|qui êtes[- ]vous|who are you|what is your name|what's your name|"
    r"quel est ton nom|comment t'appelles[- ]tu|what can you do|"
    r"que peux[- ]tu faire|que savez[- ]vous faire|quelles sont tes capacités|"
    r"what are your capabilities|quelles sources|quels documents|quelles vues|"
    r"comment fonctionnes[- ]tu|how do you work|est[- ]ce que je peux|"
    r"puis[- ]je|can i ask|can i|iza ianao|inona no anaranao|inona no azonao atao)\b", re.I)
_SUMMARY = re.compile(
    r"\b(?:résume(?:r)?|résumé|summari[sz]e|summary|fintino)\b.{0,50}"
    r"\b(?:conversation|échange|discussion|chat|resaka)\b", re.I)
_GREETINGS = re.compile(
    r"^\W*(?:bonjour|salut|bonsoir|hello|hi|hey|merci(?: beaucoup)?|"
    r"thanks|thank you(?: so much)?|salama|manao ahoana|misaotra(?: betsaka)?)[\W]*$", re.I)
_SQL = re.compile(
    r"\b(?:combien|how many|nombre de|count|total|statistiques?|statistics|"
    r"répartition|distribution|moyenne|average|pourcentage|percentage|"
    r"taux|trend|évolution|évolutions|comparer|compare|firy|isan['’]ny|"
    r"fitambaran|ampitahao|fizarana|salanisa)\b", re.I)
_DATA = re.compile(
    r"\b(?:patient|patients|admission|admissions|visite|visites|consultation|"
    r"consultations|diagnostic|diagnostics|décès|deces|mortalité|deaths|"
    r"district|commune|sexe|gender|tranche|âge|age|marary|fizahana|fitsidihana|"
    r"fahafatesana|taona|lahy|vavy)\b", re.I)
_DOCS = re.compile(
    r"\b(?:sympt[oô]mes?|maladie|maladies|disease|diseases|traitement|treatment|"
    r"soigner|treat|médicament|medicine|posologie|dosage|prévention|prevention|"
    r"protocole|guideline|recommandation|recommendation|définition|definition|"
    r"que signifie|qu'est-ce que|c'est quoi|what is|what does .{1,60} stand for|"
    r"who is|comment traiter|how to treat|health|santé|"
    r"\b(?:vih|sida|hiv|aids)\b|"
    r"fièvre|fever|douleur|pain|toux|cough|mal de tête|headache|nausée|nausea|"
    r"respirer|breath|enceinte|pregnant|aretina|soritr['’]aretina|fitsaboana|"
    r"fisorohana|fanafody)\b", re.I)
_MEDICAL = re.compile(
    r"\b(?:sympt[oô]me|maladie|disease|infection|virus|vih|sida|hiv|aids|"
    r"traitement|treatment|médicament|medicine|dosage|posologie|diagnostic|"
    r"fièvre|fever|douleur|pain|toux|cough|saignement|bleeding|grossesse|pregnan|"
    r"headache|mal de tête|nausée|nausea|respirer|breath|santé|health|aretina|"
    r"soritr['’]aretina|fitsaboana|fanafody)\b", re.I)
_MEDICAL_CONTENT = re.compile(
    r"\b(?:symptoms?|sympt[oô]mes?|treatment|traitement|transmitted|transmission|"
    r"contagious|contagieux|diagnosis|diagnostic|dosage|posologie|caused by|"
    r"causé par|means|signifie|defined as|se définit|virus|infection|disease|"
    r"infectious|contagion|prevention|prévention|spreads?|se transmet|aretina|"
    r"fitsaboana|fisorohana|mifindra)\b", re.I)
_NO_ACCESS = re.compile(
    r"\b(?:i (?:do not|don't|cannot|can't|will not|won't) have access to|"
    r"i (?:cannot|can't|will not|won't) (?:be able to )?access|"
    r"je n['’](?:ai|aurai|aurais) pas accès|je ne peux pas accéder|"
    r"je ne dispose pas d'accès|tsy afaka miditra|tsy manana fahafahana miditra)\b", re.I)
_FR_WORDS = {"qui", "es", "tu", "est", "quoi", "êtes", "vous", "comment", "combien", "les",
             "des", "une", "je", "bonjour", "quel", "quelle", "pourquoi", "peux", "c'est",
             "parles", "parlez", "merci", "salut", "et", "pour", "de", "du", "en", "chez",
             "le", "la", "dans", "sur", "avec", "oui", "fournir", "utiliser", "t'utiliser", "d'emploi"}
_EN_WORDS = {"who", "are", "you", "what", "is", "how", "many", "the", "your", "can",
             "hello", "why", "do", "does", "thanks", "speak", "and", "about", "women", "men",
             "in", "have", "any", "clue", "stand", "stands", "for", "from", "with", "health",
             "to", "of", "this", "that", "its", "there", "prevalence", "study", "reported",
             "means"}
_MG_WORDS = {"aho", "ahó", "ianao", "izy", "izahay", "isika", "ianareo", "iza", "inona",
             "aiza", "ahoana", "oviana", "firy", "ve", "tsy", "eny", "ary", "sy", "ny",
             "dia", "amin", "momba", "mba", "azafady", "misaotra", "salama", "aretina",
             "soritr'aretina", "afaka", "manana", "atao", "fa", "no", "izany",
             # mots-outils fréquents dans un texte malagasy (hors mots ambigus comme « an » ou « ho »)
             "ireo", "ireto", "izay", "rehefa", "raha", "satria", "noho", "tokony", "ilay", "azy", "aza",
             "ao", "eto", "koa", "indrindra", "amin'ny", "an'ny"}
EMERGENCY = re.compile(
    r"\b(chest pain|cannot breathe|difficulty breathing|severe bleeding|unconscious|"
    r"suicide|seizure|anaphylaxis|choking|stroke|urgence médicale|douleur thoracique|"
    r"difficulté respiratoire|hémorragie|inconscient|convulsion|anaphylaxie|avc)\b", re.I)
PATIENT_RECORD = re.compile(
    r"\b(patient[e]?\s+(?:nommé|named|appelé)|mrn|(?:dossier|historique|antécédents?).{0,40}"
    r"\bpatient)\b", re.I)
EMERGENCY_TEXT = {
    "fr": "Cela peut être une urgence médicale. Contactez immédiatement les services d'urgence locaux.",
    "en": "This may be a medical emergency. Contact local emergency services immediately.",
    "mg": "Mety ho vonjy taitra ara-pahasalamana izany. Mifandraisa avy hatrany amin'ny sampana mpamonjy voina eo an-toerana.",
}
PATIENT_MESSAGE = {
    "fr": "La consultation de dossiers individuels n'est pas disponible. Je peux répondre à des questions statistiques agrégées.",
    "en": "Looking up individual patient records is not available. I can answer aggregate statistical questions.",
    "mg": "Tsy azo jerena ny antontan-taratasin'ny marary tsirairay. Afaka mamaly fanontaniana momba ny antontan'isa mitambatra aho.",
}
NO_DATA_TEXT = {
    "fr": "Je n'ai pas de chiffre fiable pour cette question. Reformulez-la complètement.",
    "en": "I don't have a reliable figure for this. Please rephrase the question in full.",
    "mg": "Tsy manana tarehimarika azo antoka momba izany aho. Azafady, avereno amin'ny fomba mazava kokoa ny fanontaniana.",
}
ACCESS_REPLY = {
    "fr": ("Je peux répondre aux questions chiffrées sur les patients, consultations, sorties et diagnostics. "
           "Pour les questions de qualité, je m'appuie sur les documents Quality Metrics (QM)."),
    "en": ("I can answer numerical questions about patients, consultations, discharges, and diagnoses. "
           "For quality questions, I use the Quality Metrics (QM) documents."),
    "mg": ("Afaka mamaly fanontaniana momba ny isan'ny marary, ny fizahana, ny fivoahana ary ny aretina aho. "
           "Ho an'ny fanontaniana momba ny kalitao dia mampiasa ireo antontan-taratasy Quality Metrics (QM) aho."),
}
LANGUAGE_NAMES = {"en": "English", "fr": "French", "mg": "Malagasy"}
