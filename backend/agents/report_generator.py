from backend.gemini_client import call_gemini
import pathlib,json
PROMPT=pathlib.Path('prompts/report_generation.txt').read_text()

def generate_report_html(a):
 p=PROMPT.replace('<<<ANALYSES_JSON>>>',json.dumps(a))
 return call_gemini(p,max_output_tokens=1500)['text']