"""
Script to clear all data from the database
Usage: python clear_database.py
"""
import sys
import os
from pathlib import Path

# Add parent directory to path to import app modules
sys.path.insert(0, str(Path(__file__).parent))

from app.db.database import SessionLocal, engine
from app.models.task import Task
from app.models.recurring_template import RecurringTemplate


def clear_database():
    """Clear all data from tasks and recurring_templates tables"""
    db = SessionLocal()
    try:
        # Delete all tasks
        task_count = db.query(Task).count()
        db.query(Task).delete()
        
        # Delete all recurring templates
        template_count = db.query(RecurringTemplate).count()
        db.query(RecurringTemplate).delete()
        
        db.commit()
        
        print(f"Database cleared successfully!")
        print(f"   - Deleted {task_count} tasks")
        print(f"   - Deleted {template_count} recurring templates")
        
    except Exception as e:
        db.rollback()
        print(f"Error clearing database: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    print("WARNING: This will delete ALL tasks and recurring templates!")
    confirm = input("Are you sure you want to continue? (yes/no): ")
    
    if confirm.lower() in ['yes', 'y']:
        clear_database()
    else:
        print("Operation cancelled")
