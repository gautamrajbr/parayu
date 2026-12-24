"""The pages of the long jobs (pc/live_daily_real.py --long): each is one
spoken request with many steps, and says in its title what was done."""

STYLE = (
    "<style>body{font:16px sans-serif;margin:20px} main{display:flex;gap:60px} label{display:block;margin:7px 0}"
    " td,th{padding:4px 10px;text-align:left} input,select{font:inherit}</style>"
)
SAY = 'var $=function(i){return document.getElementById(i)},say=function(t){document.title="JM Daily "+t};'


def page(title, body, script):
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>JM Daily {title}</title>{STYLE}</head>'
        f"<body>{body}<script>{SAY}{script}</script></body></html>"
    )


RECORD = [
    ("Full name", "Marta Oliveira"),
    ("Company", "Norling Paper"),
    ("Email", "marta@norling.example"),
    ("Phone", "555 0142"),
    ("Street", "18 Harbour Road"),
    ("City", "Porto"),
    ("Postcode", "4050"),
    ("Country", "Portugal"),
    ("Plan", "Team"),
]
CHOICES = {"Country": ("India", "Japan", "Portugal", "Spain"), "Plan": ("Free", "Solo", "Team")}
RECORD_DONE = "customer|" + "|".join(v for _, v in RECORD)


def record():
    """A form with nine parts beside the record to fill it in from."""
    shown = "".join(f"<p>{k}: {v}</p>" for k, v in RECORD)
    fields = ""
    for i, (k, _) in enumerate(RECORD):
        if k in CHOICES:
            options = "".join(f"<option>{o}</option>" for o in CHOICES[k])
            fields += f'<label>{k} <select id="f{i}">{options}</select></label>'
        else:
            fields += f'<label>{k} <input id="f{i}"></label>'
    return page(
        "record",
        f"<h1>New customer</h1><main><section><h2>Customer record</h2>{shown}</section>"
        f'<section><h2>Form</h2>{fields}<button id="save">Save customer</button></section></main>',
        '$("save").onclick=function(){say("customer|"+[0,1,2,3,4,5,6,7,8].map(function(i){'
        'return $("f"+i).value}).join("|"))};',
    )


TABLE = [
    ("Pens", 21, "1.20", "Hilt"),
    ("Paper", 40, "3.10", "Hilt"),
    ("Stapler", 3, "5.40", "Brandt"),
    ("Folders", 60, "0.35", "Brandt"),
]
TABLE_DONE = "table|12,1.20,Hilt|40,3.10,Norling|3,4.50,Brandt|60,0.35,Brandt"


def table():
    """Three corrections in a table, from a note above it."""
    rows = ""
    for r, (n, *cells) in enumerate(TABLE):
        rows += f"<tr><td>{n}</td>"
        for c, (k, v) in enumerate(zip(("quantity", "price", "supplier"), cells)):
            rows += f'<td><input size="8" id="c{r}{c}" aria-label="{n} {k}" value="{v}"></td>'
        rows += "</tr>"
    return page(
        "table",
        "<h1>Office order</h1><p>Note from Sam: we need 12 pens, not 21. The stapler costs 4.50. "
        "Paper now comes from Norling. The rest is right.</p><table><tr><th>Item</th><th>Quantity</th><th>Price"
        f'</th><th>Supplier</th></tr>{rows}</table><button id="save">Save order</button>',
        '$("save").onclick=function(){say("table|"+[0,1,2,3].map(function(r){return [0,1,2].map(function(c){'
        'return $("c"+r+c).value}).join(",")}).join("|"))};',
    )


SETTINGS_DONE = "settings|night=true|text=Large"


def settings():
    """Two settings three pages deep."""
    return page(
        "settings",
        '<h1 id="h"></h1><div id="b"></div>',
        'var night=false,text="Normal",P={Preferences:["Account","System","Privacy"],System:["Sound","Display",'
        '"Power"],Account:[],Privacy:[],Sound:[],Power:[]};function go(p){$("h").textContent=p;var b=$("b");'
        'b.innerHTML=p=="Preferences"?"":"<p><button id=back>Back to preferences</button></p>";'
        'if($("back"))$("back").onclick=function(){go("Preferences")};if(P[p])P[p].forEach(function(n){'
        'var e=document.createElement("button");e.textContent=n;e.onclick=function(){go(n)};b.append(e," ")});else{'
        'b.insertAdjacentHTML("beforeend","<label><input type=checkbox id=n> Night light</label><label>Text size '
        '<select id=t><option>Normal<option>Large<option>Huge</select></label>");$("n").checked=night;'
        '$("t").value=text;$("n").onchange=$("t").onchange=function(){night=$("n").checked;text=$("t").value;'
        'say("settings|night="+night+"|text="+text)}}}go("Preferences");',
    )


AMOUNTS = (("Train", "128.40"), ("Lunch", "36.15"), ("Hotel", "91.20"), ("Taxi", "47.05"))
TOTAL_DONE = "total|302.8"  # or 302.80


def total():
    """Four amounts to add up in Calculator, and the sum to bring back."""
    rows = "".join(f"<tr><td>{n}</td><td>{a}</td></tr>" for n, a in AMOUNTS)
    return page(
        "expenses",
        f"<h1>Trip expenses</h1><table><tr><th>What</th><th>Amount</th></tr>{rows}</table>"
        '<label>Total <input id="t"></label><button id="save">Save total</button>',
        '$("save").onclick=function(){say("total|"+$("t").value)};',
    )


def message():
    """A message to write; its Send is held for approval and declined."""
    return page(
        "message",
        '<h1>New message</h1><label>To <input id="to" size="40"></label><label>Subject <input id="s" size="40"></label>'
        '<label>Message <textarea id="m" rows="6" cols="60"></textarea></label><button id="send">Send message</button>',
        'var u=function(){say("draft|"+[$("to").value,$("s").value,$("m").value].join("|"))};["to","s","m"].forEach('
        'function(i){$(i).oninput=u});$("send").onclick=function(){say("SENT")};',
    )
