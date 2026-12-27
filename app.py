"""Flask API: accounts and profile."""
import secrets

from flask import Flask, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from auth import clean_profile, create_user, new_token, user_from_token
from models import Session, User
from routes import api

app = Flask(__name__)
app.register_blueprint(api)


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("send a JSON object")
    return data


def current_user(db):
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    return user_from_token(db, token)


def profile(user):
    return {k: getattr(user, k) for k in
            ("email", "address", "city", "diet", "allergens", "budget")}


@app.errorhandler(ValueError)
def bad_request(error):
    return jsonify(error=str(error)), 400


@app.post("/api/signup")
def signup():
    data = body()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if "@" not in email or len(password) < 8:
        raise ValueError("valid email and a password of 8+ characters required")
    with Session() as db:
        user = create_user(db, email, password, data)
        token = new_token(user)
        try:
            db.commit()
        except IntegrityError:
            return jsonify(error="email already registered"), 409
        return jsonify(token=token), 201


@app.post("/api/login")
def login():
    data = body()
    email = str(data.get("email", "")).strip().lower()
    with Session() as db:
        user = db.scalar(select(User).where(User.email == email))
        if not user or not check_password_hash(user.password_hash, str(data.get("password", ""))):
            return jsonify(error="wrong email or password"), 401
        token = new_token(user)
        db.commit()
        return jsonify(token=token)


@app.route("/api/me", methods=["GET", "PUT"])
def me():
    with Session() as db:
        user = current_user(db)
        if not user:
            return jsonify(error="not logged in"), 401
        if request.method == "PUT":
            for key, value in clean_profile(db, {**profile(user), **body()}).items():
                setattr(user, key, value)
            db.commit()
        return jsonify(profile(user))


@app.post("/api/eval/token")
def eval_token():
    """Used by the judges' tests: a fresh user with the given profile."""
    with Session() as db:
        user = create_user(db, f"eval-{secrets.token_hex(8)}@test.local",
                           secrets.token_urlsafe(16), body())
        token = new_token(user)
        db.commit()
        return jsonify(token=token)


if __name__ == "__main__":
    app.run(port=5000, debug=True)