import json, sys
from tawjih_eval.schema import Cas
from tawjih_eval.donnees import question_attendue, sujets
src, dst = sys.argv[1], sys.argv[2]
connus = sujets()
with open(dst,"w") as f:
    for l in open(src):
        o = json.loads(l); a = o["attendu"]
        a["hors_guide"] = bool(a["sujets"]) and connus[a["sujets"][0]].hors_guide
        c = Cas.model_validate(o)
        a["question"] = question_attendue(c.profil, c.attendu)
        f.write(json.dumps(o, ensure_ascii=False)+"\n")
