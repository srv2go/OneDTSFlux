#!/usr/bin/env python
"""Simple runner script to start the Flask app"""

if __name__ == '__main__':
    from app import app, socketio
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
