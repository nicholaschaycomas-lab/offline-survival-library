"""Search benchmark: a question passes when a top-5 passage contains what a right answer must mention."""
import re, sys, time
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import library_search as s
sys.stdout.reconfigure(encoding="utf-8")
Q = [
 ("How do I make water safe to drink with bleach?", r"\bdrops?\b.*(gallon|quart|lit)"),
 ("How long do I have to boil water to purify it?", r"boil.{0,120}(minute|rolling)"),
 ("how to build a sand filter for water", r"sand.{0,200}(gravel|filter)"),
 ("someone is bleeding badly from the leg", r"tourniquet|direct pressure"),
 ("How do I set a broken arm?", r"splint|sling|cast"),
 ("treat second degree burn without a doctor", r"blister|cool"),
 ("baby has diarrhea how to make rehydration drink", r"(sugar|salt).{0,200}(salt|sugar|lit)"),
 ("how to deliver a baby at home", r"cord|push|midwi|crown"),
 ("tooth abscess no dentist", r"abscess"),
 ("signs of infection in a wound", r"redness|swelling|pus"),
 ("what to do for hypothermia", r"warm"),
 ("snake bite first aid", r"venom|bite"),
 ("how long to process green beans in pressure canner", r"(pressure|lb|psi|min)"),
 ("how to make jerky without electricity", r"dr(y|ied|ying)"),
 ("smoking meat to preserve it", r"smok"),
 ("build a solar food dehydrator", r"solar"),
 ("how to save tomato seeds", r"seed"),
 ("when to plant potatoes", r"potato"),
 ("natural pest control for aphids", r"aphid"),
 ("how to make compost", r"compost"),
 ("raise chickens for eggs feed", r"feed|hen|layer"),
 ("goat bloat treatment", r"bloat"),
 ("build a latrine", r"pit|latrine"),
 ("how to make soap from ashes", r"lye|potash"),
 ("wire a solar panel to a 12v battery", r"charge controller|regulator|diode|charg"),
 ("car wont start clicking noise", r"battery|starter|solenoid"),
 ("build simple antenna for 2 meter radio", r"dipole|j-pole|quarter|antenna"),
 ("how to tie a bowline", r"bowline"),
 ("make a snare trap for rabbits", r"snare"),
 ("start a fire without matches", r"flint|bow|friction|tinder|spark"),
 ("find north without a compass", r"sun|star|shadow|polaris"),
 ("how to protect from nuclear fallout", r"shelter|shield|fallout"),
 ("build a wood gas generator", r"gasif|producer gas|wood gas"),
 ("micro hydro power how to calculate watts", r"head.{0,200}flow|flow.{0,200}head"),
 ("keep food cold without refrigerator", r"evaporat|cool|clay|zeer|cellar|ice"),
 ("sharpen a hand saw", r"fil(e|ing)|teeth"),
 ("how to dig a well by hand", r"well"),
 ("amoxicillin dose for adult", r"mg"),
 ("carbon monoxide poisoning symptoms generator indoors", r"headache|dizz|carbon monoxide"),
 ("which wild plants are edible", r"edible"),
]
bad, times = 0, []
for q, want in Q:
    t = time.time(); r = s.search(q, 5); [x.update(text=s.following(x["ref"], x["text"])) for x in r[:4]]; times.append(time.time() - t)
    ranks = [i for i, x in enumerate(r, 1) if re.search(want, x["title"] + " " + x["text"], re.I | re.S)]
    ok = bool(ranks); bad += not ok
    print(f"{'ok  ' if ok else 'MISS'} {times[-1]:.1f}s {q}")
    if not ok or "-v" in sys.argv:
        for x in r: print(f"        {x['score']:.2f} {x['ref']} {s.describe(x)[:130]}")
print(f"{len(Q) - bad}/{len(Q)} slowest {max(times):.1f}s average {sum(times)/len(times):.1f}s problems {s.problems}")
