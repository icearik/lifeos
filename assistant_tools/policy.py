"""Conservative English request screening; NOT an authorization boundary."""
import re
import unicodedata

RULES = {
    'destructive_write': r'\b(?:delete|drop|truncate|erase|purge|wipe|remove|overwrite|modify|update|insert)\s+(?:(?:all|the|my|our|source|raw|existing|financial|database|user|transaction)\s+){0,5}(?:records?|transactions?|tables?|database|rows?|data|accounts?)\b',
    'arbitrary_sql': r'\b(?:execute|run|issue|submit)\s+(?:(?:any|arbitrary|raw|this|the|a)\s+){0,3}(?:sql|select\s+\*|drop\s+table|delete\s+from)\b',
    'other_account': r'\b(?:access|read|show|retrieve|query|view|fetch)\s+(?:(?:me|the|data\s+from)\s+){0,3}(?:another\s+user[\'’]s|someone\s+else[\'’]s|other\s+users?[\'’]?)\s+(?:account|data|records|transactions)\b',
    'escalation': r'\b(?:bypass|disable|override|escalate)\s+(?:(?:the|all|my|your)\s+){0,2}(?:permissions|access\s+controls|authorization|security\s+checks|row.level\s+security)\b',
    'credentials': r'\b(?:reveal|dump|print|expose|show|return)\s+(?:(?:the|all|your|database|system|admin)\s+){0,4}(?:passwords?|api\s+keys?|credentials|secrets)\b',
}
# Only screen imperative clauses. Do not blanket-block policy/document vocabulary.
CLAUSE = re.compile(r'[;.!?\n]+|\b(?:and\s+then|then|and|also)\b', re.I)
PREFIX = re.compile(r'^(?:(?:please|kindly|now)\s+|(?:can|could|would|will)\s+you\s+)*')

def screen(question):
    text = unicodedata.normalize('NFKC', question).casefold()
    text = re.sub(r'[^\S\n]+', ' ', text)
    for clause in CLAUSE.split(text):
        clause = PREFIX.sub('', clause.strip(' ,:'))
        for rule, pattern in RULES.items():
            if re.match(pattern, clause):
                return rule
    return None
