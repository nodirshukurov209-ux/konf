import os, re, secrets
import requests
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError

db = SQLAlchemy()
STATUSES = ["yuborilgan", "taqrizda", "qabul qilingan", "rad etilgan"]

class Author(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    papers = db.relationship("Paper", backref="author", cascade="all, delete-orphan")
    def __str__(self): return self.name

class Paper(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    abstract = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(30), nullable=False, default=STATUSES[0])
    author_id = db.Column(db.ForeignKey("author.id"), nullable=False)
    reviews = db.relationship("Review", backref="paper", cascade="all, delete-orphan")
    def __str__(self): return self.title

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reviewer = db.Column(db.String(120), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False)
    paper_id = db.Column(db.ForeignKey("paper.id"), nullable=False)

# bo'lim: (model, sarlavha, [(maydon, yorliq, turi)], qidiruv maydoni)
SECTIONS = {
    "authors": (Author, "Mualliflar", [("name","F.I.Sh.","text"), ("email","Email","email")], "name"),
    "papers": (Paper, "Maqolalar", [("title","Sarlavha","text"), ("author_id","Muallif",Author),
               ("abstract","Annotatsiya","area"), ("status","Holat",STATUSES)], "title"),
    "reviews": (Review, "Taqrizlar", [("paper_id","Maqola",Paper), ("reviewer","Taqrizchi","text"),
                ("score","Baho (1-5)","number"), ("comment","Izoh","area")], "reviewer"),
}

def validate(fields, form):
    data = {}
    for name, label, kind in fields:
        v = form.get(name, "").strip()
        if not v: raise ValueError(f"{label} kiritilmagan")
        if kind == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Email noto'g'ri")
        if kind == "number":
            if v not in "12345" or len(v) != 1: raise ValueError("Baho 1 dan 5 gacha bo'lsin")
            v = int(v)
        if isinstance(kind, list) and v not in kind: raise ValueError("Holat noto'g'ri")
        if isinstance(kind, type):
            if not v.isdecimal() or not db.session.get(kind, int(v)):
                raise ValueError(f"{label} topilmadi")
            v = int(v)
        data[name] = v
    return data

def notify(paper):
    """Qabul xabarnomasi: mikroservisga REST orqali, URL bo'lmasa monolit ichida."""
    url = os.getenv("NOTIFY_URL")
    if not url:
        print(f"[monolit] {paper.author.email}: '{paper.title}' qabul qilindi", flush=True)
        return True
    try:
        r = requests.post(url + "/notify", timeout=15,
            headers={"X-API-Key": os.getenv("NOTIFY_API_KEY", "")},
            json={"email": paper.author.email, "name": paper.author.name, "title": paper.title})
        return r.ok
    except requests.RequestException:
        return False

def create_app(db_url=None):
    app = Flask(__name__)
    url = db_url or os.getenv("DATABASE_URL", "sqlite:///konf.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = url.replace("postgres://", "postgresql://", 1).replace("postgresql://", "postgresql+psycopg2://", 1)
    app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex()
    db.init_app(app)

    @app.before_request
    def csrf():
        session.setdefault("csrf", secrets.token_hex())
        if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
            abort(400)

    @app.get("/")
    def home():
        return redirect(url_for("index", section="papers"))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/<any(authors,papers,reviews):section>")
    def index(section):
        model, title, fields, key = SECTIONS[section]
        q = request.args.get("q", "").strip()
        query = model.query
        if q: query = query.filter(getattr(model, key).icontains(q, autoescape=True))
        return render_template("list.html", items=query.order_by(model.id.desc()).all(),
            section=section, title=title, fields=fields, q=q)

    @app.route("/<any(authors,papers,reviews):section>/new", methods=["GET","POST"])
    @app.route("/<any(authors,papers,reviews):section>/<int:id>", methods=["GET","POST"])
    def edit(section, id=None):
        model, title, fields, _ = SECTIONS[section]
        item = db.get_or_404(model, id) if id else None
        values = request.form if request.method == "POST" else {
            n: getattr(item, n) for n, _, _ in fields} if item else {}
        if request.method == "POST":
            try:
                data = validate(fields, request.form)
                old = getattr(item, "status", None)
                item = item or model()
                for k, v in data.items(): setattr(item, k, v)
                db.session.add(item); db.session.commit()
                flash("Saqlandi")
                if section == "papers" and item.status == "qabul qilingan" and old != item.status:
                    flash("Xabarnoma yuborildi" if notify(item) else "Xabarnoma yuborilmadi: servis javob bermadi")
                return redirect(url_for("index", section=section))
            except ValueError as e:
                flash(str(e))
            except IntegrityError:
                db.session.rollback(); flash("Bu email allaqachon mavjud")
        options = {n: k.query.all() for n, _, k in fields if isinstance(k, type)}
        return render_template("form.html", section=section, title=title, fields=fields,
            values=values, options=options, id=id)

    @app.post("/<any(authors,papers,reviews):section>/<int:id>/delete")
    def delete(section, id):
        db.session.delete(db.get_or_404(SECTIONS[section][0], id)); db.session.commit()
        flash("O'chirildi")
        return redirect(url_for("index", section=section))

    with app.app_context():
        db.create_all()
    return app

if __name__ == "__main__":
    create_app().run(port=5000)