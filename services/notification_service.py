# services/notification_service.py
from database.db import db, Alert

def get_user_alerts(user_id, unread_only=False):
    q = Alert.query.filter_by(user_id=user_id)
    if unread_only:
        q = q.filter_by(is_read=False)
    return q.order_by(Alert.created_at.desc()).all()

def mark_alert_read(alert_id):
    a = Alert.query.get(alert_id)
    if a:
        a.is_read = True
        db.session.commit()

def mark_all_read(user_id):
    Alert.query.filter_by(user_id=user_id, is_read=False).update({'is_read': True})
    db.session.commit()

def count_unread(user_id):
    return Alert.query.filter_by(user_id=user_id, is_read=False).count()