from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
import datetime

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///university.db'

db = SQLAlchemy()
db.init_app(app)

class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    has_projector = db.Column(db.Boolean, nullable=False)



with app.app_context():
    db.create_all()

@app.route("/add_room", methods=["POST"])
def add_room():

    data = request.get_json()

    new_room = Room (
        name = data ["name"],
        capacity = data["capacity"],
        has_projector = data["has_projector"]
    )

    db.session.add(new_room)
    db.session.commit()

    return jsonify({"message": "Room added successfully"}), 201

@app.route("/rooms_info")
def rooms_info():
    all_rooms = db.session.execute(db.select(Room)).scalars().all()

    result = []

    for room in all_rooms:
        result.append({
            "id": room.id,
            "name": room.name,
            "capacity": room.capacity,
            "has_projector": room.has_projector
        })

    return jsonify(result)

@app.route("/clean_rooms", methods=["DELETE"])
def clean_rooms():
    db.session.execute(db.delete(Room))
    db.session.commit()

    return jsonify({"message": "All rooms have been deleted successfully."}), 200


@app.route("/update_room/<int:room_id>", methods=["PUT"])
def update_room(room_id):
    room = db.session.get(Room, room_id)

    if room is None:
        return jsonify({"error": "Room not found"}), 404

    data = request.get_json()

    room.name = data["name"]
    room.capacity = data["capacity"]
    room.has_projector = data["has_projector"]

    db.session.commit()

    return jsonify({"message": "Room updated successfully"}), 200

if __name__ == '__main__':
    app.run(debug=True)