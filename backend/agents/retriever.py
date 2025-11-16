from backend.gemini_client import call_gemini
import pathlib,json
PROMPT=pathlib.Path('prompts/retrieval.txt').read_text()

def retrieve_cases_for_clause(t):
 p=PROMPT.replace('<<<CLAUSE_TEXT>>>',t)
 r=call_gemini(p)['text']
 try:return json.loads(r[r.find('['):])
 except:return []