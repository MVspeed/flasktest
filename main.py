import re

from flask import Flask, request, jsonify, render_template
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///classroom_scheduler.db'
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'connect_args': {'timeout': 10}}
db = SQLAlchemy()
db.init_app(app)


time_pattern = r"^(?:[01]\d|2[0-3]):[0-5]\d$"

class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    computers_count = db.Column(db.Integer, nullable=False, default=0)


class Teacher(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    subject = db.Column(db.String(100), nullable=False)


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(20), nullable=False)
    requires_computers = db.Column(db.Boolean, nullable=False, default=False)


class Section(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    student_count = db.Column(db.Integer, nullable=False)


class Schedule(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    room_id = db.Column(db.Integer, db.ForeignKey("room.id"), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teacher.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    section_id = db.Column(db.Integer, db.ForeignKey("section.id"), nullable=False)

    day = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(5), nullable=False)
    end_time = db.Column(db.String(5), nullable=False)


with app.app_context():
    db.create_all()

@app.route("/")
def home():
    return render_template("index.html")


#post routes
@app.route("/add_section", methods=["POST"])
def add_section():
    data = request.get_json()

    section = Section(
        name=data["name"],
        student_count=data["student_count"]
    )

    db.session.add(section)
    db.session.commit()
    return jsonify({
        "message": "Section added successfully",
        "section_id": section.id
    }), 201


@app.route("/add_room", methods=["POST"])
def add_room():
    data = request.get_json()
    room = Room(
        name=data["name"],
        capacity=data["capacity"],
        computers_count=data["computers_count"]
    )
    db.session.add(room)
    db.session.commit()
    return jsonify({
        "message": "Room added successfully",
        "room_id": room.id
    }), 201


@app.route("/add_teacher", methods=["POST"])
def add_teacher():
    data = request.get_json()
    teacher = Teacher(
        name=data["name"],
        subject=data["subject"]
    )
    db.session.add(teacher)
    db.session.commit()
    return jsonify({
        "message": "Teacher added successfully",
        "teacher_id": teacher.id
    }), 201


@app.route("/add_course", methods=["POST"])
def add_course():
    data = request.get_json()
    course = Course(
        name=data["name"],
        code=data["code"],
        requires_computers=data["requires_computers"]
    )
    db.session.add(course)
    db.session.commit()
    return jsonify({
        "message": "Course added successfully",
        "course_id": course.id,
        "requires_computers": course.requires_computers
    }), 201


@app.route("/add_schedule", methods=["POST"])
def add_schedule():
    data = request.get_json()
    if data is None:
        return jsonify({"error": "Invalid JSON data"}), 400 

    fields = ["room_id", "teacher_id", "course_id", "section_id", "day", "start_time", "end_time"]
    for field in fields:
        if field not in data:
            return jsonify({"error": f"Missing field: {field}"}), 400
        
    start_time = data["start_time"]
    end_time = data["end_time"]

    if not re.match(time_pattern, start_time) or not re.match(time_pattern, end_time):
        return jsonify({"error": "Invalid time format"}), 400

    if start_time >= end_time:
        return jsonify({"error": "Start time must be earlier than end time"}), 400

    # Serialize schedule writes. BEGIN IMMEDIATE obtains SQLite's write
    # reservation before the conflict check, preventing two requests from
    # both checking an empty slot and then booking it.
    db.session.execute(text("BEGIN IMMEDIATE"))

    room = db.session.get(Room, data["room_id"])
    teacher = db.session.get(Teacher, data["teacher_id"])
    course = db.session.get(Course, data["course_id"])
    section = db.session.get(Section, data["section_id"])
    
    if room is None:
        return jsonify({"error": "Room not found"}), 404

    if teacher is None:
        return jsonify({"error": "Teacher not found"}), 404

    if course is None:
        return jsonify({"error": "Course not found"}), 404
    
    if section is None:
        return jsonify({"error": "Section not found"}), 404

    if room.capacity < section.student_count:
        return jsonify({"error": "Room capacity is too small"}), 400

    if course.requires_computers and room.computers_count < section.student_count:
        return jsonify({"error": "Not enough computers in room"}), 400


    existing_schedules = db.session.execute(
        db.select(Schedule).where(
            (
                (Schedule.room_id == room.id) |
                (Schedule.teacher_id == teacher.id) | #SQL operators
                (Schedule.section_id == section.id)
            ) &
            (Schedule.day == data["day"])
        )
    ).scalars().all()


    for old in existing_schedules:
        if (
            start_time < old.end_time and
            end_time > old.start_time
        ):
            return jsonify({
                "error": "Schedule conflict detected"
            }), 409

    schedule = Schedule(
        room_id=data["room_id"],
        teacher_id=data["teacher_id"],
        course_id=data["course_id"],
        section_id=data["section_id"],
        day=data["day"],
        start_time=data["start_time"],
        end_time=data["end_time"]
    )
    db.session.add(schedule)
    db.session.commit()
    return jsonify({
        "message": "Schedule added successfully",
        "schedule_id": schedule.id
    }), 201

#get routes

#this function can provide all the schedules for a specific section in the database with their details
@app.route("/schedules/section/<int:id>", methods=["GET"])
def get_schedules(id):
    schedules = db.session.execute(
        db.select(Schedule).where(Schedule.section_id == id)
    ).scalars().all()

    result = []

    for schedule in schedules:
        result.append({
            "id": schedule.id,
            "room_id": schedule.room_id,
            "teacher_id": schedule.teacher_id,
            "course_id": schedule.course_id,
            "section_id": schedule.section_id,
            "day": schedule.day,
            "start_time": schedule.start_time,
            "end_time": schedule.end_time
        })
    return jsonify(result), 200


#this function can provide all the sections in the database with their details
@app.route("/sections", methods=["GET"])
def get_sections():
    sections = db.session.execute(db.select(Section)).scalars().all()
    result = []
    for section in sections:
        result.append({
            "id": section.id,
            "name": section.name,
            "student_count": section.student_count
        })
    return jsonify(result), 200


#this function can provide all the rooms in the database with their details
@app.route("/rooms", methods=["GET"])
def get_rooms():
    rooms = db.session.execute(db.select(Room)).scalars().all()
    result = []
    for room in rooms:
        result.append({
            "id": room.id,
            "name": room.name,
            "capacity": room.capacity,
            "computers_count": room.computers_count 
        })
    return jsonify(result), 200


#this function can provide all the teachers in the database with their details
@app.route("/teachers", methods=["GET"])
def get_teachers():
    teachers = db.session.execute(db.select(Teacher)).scalars().all()
    result = []
    for teacher in teachers:
        result.append({
            "id": teacher.id,
            "name": teacher.name,
            "subject": teacher.subject
        })
    return jsonify(result), 200



#this function can provide all the courses in the database with their details
@app.route("/courses", methods=["GET"])
def get_courses():
    courses = db.session.execute(db.select(Course)).scalars().all()
    result = []
    for course in courses:
        result.append({
            "id": course.id,
            "name": course.name,
            "code": course.code,
            "requires_computers": course.requires_computers
        })
    return jsonify(result), 200


#put routes


#update room details with its id
@app.route("/room/<int:id>", methods=["PATCH"])
def update_room(id):
    room = db.session.get(Room, id)

    if room is None:
        return jsonify({"error": "Room not found"}), 404

    data = request.get_json()
    if data is None:
        return jsonify({"error": "Invalid JSON data"}), 400
    
    if "name" in data:
        room.name = data["name"]
    if "capacity" in data:
        room.capacity = data["capacity"]
    if "computers_count" in data:
        room.computers_count = data["computers_count"]

    db.session.commit()
    return jsonify({"message": "Room updated successfully"}), 200


#use it to change teacher details with its id
@app.route("/teacher/<int:id>", methods=["PATCH"])
def update_teacher(id):
    teacher = db.session.get(Teacher, id)

    if teacher is None:
        return jsonify({"error": "Teacher not found"}), 404

    data = request.get_json()
    if data is None:
        return jsonify({"error": "Invalid JSON data"}), 400
    
    if "name" in data:
        teacher.name = data["name"]
    if "subject" in data:
        teacher.subject = data["subject"]

    db.session.commit()
    return jsonify({"message": "Teacher updated successfully"}), 200


#use it to change course details with its id
@app.route("/course/<int:id>", methods=["PATCH"])
def update_course(id):
    course = db.session.get(Course, id)

    if course is None:
        return jsonify({"error": "Course not found"}), 404

    data = request.get_json()
    if data is None:
        return jsonify({"error": "Invalid JSON data"}), 400
    
    if "name" in data:
        course.name = data["name"]
    if "code" in data:
        course.code = data["code"]
    if "requires_computers" in data:
        course.requires_computers = data["requires_computers"]

    db.session.commit()
    return jsonify({"message": "Course updated successfully"}), 200


#use it to change section details with its id
@app.route("/section/<int:id>", methods=["PATCH"])
def update_section(id):
    section = db.session.get(Section, id)

    if section is None:
        return jsonify({"error": "Section not found"}), 404

    data = request.get_json()
    if data is None:
        return jsonify({"error": "Invalid JSON data"}), 400
    
    if "name" in data:
        section.name = data["name"]
    if "student_count" in data:
        section.student_count = data["student_count"]

    db.session.commit()
    return jsonify({"message": "Section updated successfully"}), 200


#use it to change schedule details with its id
@app.route("/schedule/<int:id>", methods=["PATCH"])
def update_schedule(id):
    data = request.get_json()
    if data is None:
        return jsonify({"error": "Invalid JSON data"}), 400

    # Acquire the SQLite write reservation before reading the current record
    # and checking conflicts. A competing update waits, then sees the commit.
    db.session.execute(text("BEGIN IMMEDIATE"))

    schedule = db.session.get(Schedule, id)

    if schedule is None:
        return jsonify({"error": "Schedule not found"}), 404

    room_id = data.get("room_id", schedule.room_id)
    teacher_id = data.get("teacher_id", schedule.teacher_id)
    course_id = data.get("course_id", schedule.course_id)
    section_id = data.get("section_id", schedule.section_id)
    day = data.get("day", schedule.day)
    start_time = data.get("start_time", schedule.start_time)
    end_time = data.get("end_time", schedule.end_time)

    if "day" in data:
        if not isinstance(day, str) or day.strip() == "":
            return jsonify({"error": "Invalid day"}), 400

    if "start_time" in data:
        if not re.match(time_pattern, start_time):
            return jsonify({"error": "Invalid start time format"}), 400

    if "end_time" in data:
        if not re.match(time_pattern, end_time):
            return jsonify({"error": "Invalid end time format"}), 400

    if start_time >= end_time:
        return jsonify({"error": "Start time must be before end time"}), 400

    room = db.session.get(Room, room_id)
    teacher = db.session.get(Teacher, teacher_id)
    course = db.session.get(Course, course_id)
    section = db.session.get(Section, section_id)

    if room is None:
        return jsonify({"error": "Room not found"}), 404

    if teacher is None:
        return jsonify({"error": "Teacher not found"}), 404

    if course is None:
        return jsonify({"error": "Course not found"}), 404

    if section is None:
        return jsonify({"error": "Section not found"}), 404

    if room.capacity < section.student_count:
        return jsonify({
            "error": "Room is too small for this section",
            "room_capacity": room.capacity,
            "student_count": section.student_count
        }), 400

    if course.requires_computers and room.computers_count < section.student_count:
        return jsonify({
            "error": "Not enough computers for this course in the selected room",
            "computers_count": room.computers_count,
            "student_count": section.student_count
        }), 400

    conflicts = db.session.execute(
        db.select(Schedule).where(
            Schedule.id != id,
            Schedule.day == day,
            Schedule.start_time < end_time,
            Schedule.end_time > start_time,
            db.or_(
                Schedule.room_id == room_id,
                Schedule.teacher_id == teacher_id,
                Schedule.section_id == section_id
            )
        )
    ).scalars().all()

    if conflicts:
        return jsonify({
            "error": "Schedule conflict detected",
            "conflicting_schedule_ids": [item.id for item in conflicts]
        }), 409

    schedule.room_id = room_id
    schedule.teacher_id = teacher_id
    schedule.course_id = course_id
    schedule.section_id = section_id
    schedule.day = day
    schedule.start_time = start_time
    schedule.end_time = end_time

    db.session.commit()
    return jsonify({"message": "Schedule updated successfully"}), 200



#delete routes

#delete a room by its id
@app.route("/room/<int:id>", methods=["DELETE"])
def delete_room(id):
    room = db.session.get(Room, id)

    if room is None:
        return jsonify({"error": "Room not found"}), 404

    schedules = db.session.execute(
        db.select(Schedule).where(Schedule.room_id == id)
    ).scalars().all()

    if schedules and request.args.get("force") != "true":
        return jsonify({
            "warning": "This room is used in the schedule",
            "affected_count": len(schedules)
        }), 409
    
    for schedule in schedules:
        db.session.delete(schedule)

    db.session.delete(room)
    db.session.commit()

    return jsonify({
        "message": "Room and related schedules deleted successfully",
        "deleted_schedules": len(schedules)
    }), 200


#delete a teacher by its id
@app.route("/teacher/<int:id>", methods=["DELETE"])
def delete_teacher(id):
    teacher = db.session.get(Teacher, id)

    if teacher is None:
        return jsonify({"error": "Teacher not found"}), 404

    schedules = db.session.execute(
        db.select(Schedule).where(Schedule.teacher_id == id)
    ).scalars().all()

    if schedules and request.args.get("force") != "true": 
        return jsonify({
            "warning": "This teacher is used in the schedule",
            "affected_count": len(schedules)
        }), 409

    for schedule in schedules:
        db.session.delete(schedule)

    db.session.delete(teacher)
    db.session.commit()

    return jsonify({"message": "Teacher deleted successfully"}), 200


#delete a course by its id
@app.route("/course/<int:id>", methods=["DELETE"])
def delete_course(id):
    course = db.session.get(Course, id)

    if course is None:
        return jsonify({"error": "Course not found"}), 404
    schedules = db.session.execute(
        db.select(Schedule).where(Schedule.course_id == id)
    ).scalars().all()

    if schedules and request.args.get("force") != "true":
        return jsonify({
            "warning": "This course is used in the schedule",
            "affected_count": len(schedules)
        }), 409
    
    for schedule in schedules:
        db.session.delete(schedule)

    db.session.delete(course)
    db.session.commit()

    return jsonify({"message": "Course deleted successfully"}), 200


#delete a section by its id
@app.route("/section/<int:id>", methods=["DELETE"])
def delete_section(id):
    section = db.session.get(Section, id)

    if section is None:
        return jsonify({"error": "Section not found"}), 404

    schedules = db.session.execute(
        db.select(Schedule).where(Schedule.section_id == id)
    ).scalars().all()   

    if schedules and request.args.get("force") != "true":
        return jsonify({
            "warning": "This section is used in the schedule",
            "affected_count": len(schedules)
        }), 409

    for schedule in schedules:
        db.session.delete(schedule)

    db.session.delete(section)
    db.session.commit()

    return jsonify({"message": "Section deleted successfully"}), 200


#delete a schedule by its id
@app.route("/schedule/<int:id>", methods=["DELETE"])
def delete_schedule(id):
    schedule = db.session.get(Schedule, id)

    if schedule is None:
        return jsonify({"error": "Schedule not found"}), 404

    db.session.delete(schedule)
    db.session.commit()

    return jsonify({"message": "Schedule deleted successfully"}), 200



if __name__ == '__main__':
    app.run(debug=True)
