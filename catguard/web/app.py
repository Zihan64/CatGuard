"""Flask dashboard on Node A: last night, weekly trend, both spots, and why an alert fired."""
from flask import Flask, jsonify, render_template


def create_app(db_conn):
    app = Flask(__name__)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/summary")
    def summary():
        # TODO: last 24 h bouts per node, total rest, breathing coverage, current status
        return jsonify({"status": "normal", "note": "framework placeholder"})

    @app.get("/api/history")
    def history():
        # TODO: daily features and scores for the last 14 days
        return jsonify([])

    return app
