"""
Quick script to check tasks in database
"""
import sys
sys.path.append('.')

from app.db.database import SessionLocal
from app.models.task import Task, TaskStatus
from datetime import datetime

db = SessionLocal()

print("\n=== ALL TASKS IN DATABASE ===")
tasks = db.query(Task).all()
print(f"Total tasks: {len(tasks)}\n")

for task in tasks:
    print(f"ID: {task.id}")
    print(f"  Title: {task.title}")
    print(f"  Status: {task.status}")
    print(f"  Start Time: {task.start_time}")
    print(f"  Duration: {task.duration_minutes} min")
    print(f"  Is Fixed: {task.is_fixed}")
    print()

print("\n=== SCHEDULED TASKS ===")
scheduled = db.query(Task).filter(Task.status == TaskStatus.SCHEDULED).all()
print(f"Total scheduled: {len(scheduled)}\n")

for task in scheduled:
    print(f"{task.id}: {task.title} at {task.start_time}")

db.close()
