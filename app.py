import eventlet
eventlet.monkey_patch()

from flask import Flask, render_template, request, jsonify, send_from_directory, send_file, make_response
from flask_socketio import SocketIO, emit
from flask_cors import CORS
import json
import logging
import time
import threading
from datetime import datetime
import os
from werkzeug.utils import secure_filename
import sys
import pandas as pd

# Try to import reportlab
try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import letter
    REPORTLAB_AVAILABLE = True
except:
    REPORTLAB_AVAILABLE = False

import io

# Import custom modules
from pcsc_handler import PCSCHandler
from manifest_manager import ManifestManager
from test_campaign import TestCampaign
from tlv_parser import TLVParser
from inapp_api import InAppAPI

app = Flask(__name__, static_folder='static', static_url_path='/static')
app.config['SECRET_KEY'] = 'emv_testing_platform_secret_2024'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

socketio = SocketIO(app, cors_allowed_origins="*", async_mode="eventlet")
CORS(app)

pcsc_handler = PCSCHandler()
manifest_manager = ManifestManager()
tlv_parser = TLVParser()
inapp_api = InAppAPI()

pcsc_handler.set_socketio(socketio)

current_campaign = None
active_manifest = None
test_results = []

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('emv_test_app.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/campaign')
def campaign():
    return render_template('campaign.html')

@app.route('/manual')
def manual():
    return render_template('manual.html')

@app.route('/inapp')
def inapp():
    return render_template('inapp.html')

@app.route('/results')
def results():
    return render_template('results.html')

@app.route('/api/status', methods=['GET'])
def get_status():
    try:
        readers = pcsc_handler.get_readers()
        status = {
            'application': 'running',
            'timestamp': datetime.now().isoformat(),
            'readers': readers,
            'active_campaign': current_campaign is not None,
            'manifest_loaded': active_manifest is not None,
            'total_results': len(test_results)
        }
        return jsonify(status)
    except Exception as e:
        logger.error(f"Status error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/readers', methods=['GET'])
def get_readers():
    try:
        readers = pcsc_handler.get_readers()
        return jsonify({'readers': readers})
    except Exception as e:
        logger.error(f"Readers error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/upload_manifest', methods=['POST'])
def upload_manifest():
    global active_manifest
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No selected file'}), 400

        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)

        manifest_manager.load_manifest(file_path)
        active_manifest = manifest_manager.manifest

        summary = manifest_manager.get_summary()
        return jsonify({
            'success': True,
            'message': 'Manifest uploaded and validated',
            'summary': summary
        })

    except Exception as e:
        logger.error(f"Manifest upload error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/manifest_summary', methods=['GET'])
def get_manifest_summary():
    try:
        if not active_manifest:
            return jsonify({'error': 'No manifest loaded'}), 400

        summary = manifest_manager.get_summary()
        return jsonify(summary)
    except Exception as e:
        logger.error(f"Summary error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/test_cases', methods=['GET'])
def get_test_cases():
    # THIS IS THE ONLY VERSION THAT WORKS 100%
    try:
        if not active_manifest or not hasattr(manifest_manager, 'manifest') or manifest_manager.manifest is None:
            return jsonify({"test_cases": []})

        card_image = request.args.get('card_image')
        tests = manifest_manager.get_test_cases(card_image)

        # Force it to be a list
        if not isinstance(tests, list):
            tests = []

        # Add card_image to each test if missing (some manifests forget this)
        for t in tests:
            if 'card_image' not in t:
                t['card_image'] = card_image or 'unknown'

        resp = jsonify({"test_cases": tests})
        resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        resp.headers['Pragma'] = 'no-cache'
        resp.headers['Expires'] = '0'
        return resp

    except Exception as e:
        print("TEST CASES ERROR:", str(e))  # This prints in your terminal
        import traceback
        traceback.print_exc()
        return jsonify({"test_cases": []})
    
@app.route('/api/test_campaign', methods=['POST'])
def start_test_campaign():
    global current_campaign
    try:
        data = request.json
        campaign_config = data.get('campaign')
        if not campaign_config:
            return jsonify({'error': 'Invalid campaign config'}), 400

        campaign_name = campaign_config.get('campaign_name', 'Unnamed Campaign')
        current_campaign = TestCampaign(manifest_manager.manifest, pcsc_handler, socketio, campaign_name)
        threading.Thread(target=current_campaign.execute_campaign, args=(campaign_config,)).start()

        return jsonify({
            'success': True,
            'campaign_id': current_campaign.campaign_id,
            'campaign_name': campaign_name,
            'message': 'Campaign started'
        })
    except Exception as e:
        logger.error(f"Campaign start error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/campaign_names', methods=['GET'])
def get_campaign_names():
    """Get list of all campaign names for filtering"""
    try:
        names = TestCampaign.get_all_campaign_names()
        return jsonify({'campaign_names': names})
    except Exception as e:
        logger.error(f"Error getting campaign names: {str(e)}")
        return jsonify({'campaign_names': []})

@app.route('/api/test_campaign/stop', methods=['POST'])
def stop_test_campaign():
    global current_campaign
    try:
        if current_campaign:
            current_campaign.stop_campaign()
            return jsonify({'success': True, 'message': 'Campaign stopped'})
        return jsonify({'error': 'No active campaign'}), 400
    except Exception as e:
        logger.error(f"Campaign stop error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/persobridge/load_profile', methods=['POST'])
def persobridge_load_profile():
    """Endpoint to perform PersoBridge SELECT and LOAD PROFILE for a card image on a reader."""
    try:
        data = request.get_json() or {}
        reader_index = int(data.get('reader_index', 0))
        card_image = data.get('card_image')

        if not card_image:
            return jsonify({'error': 'card_image is required'}), 400

        logger.info(f"PersoBridge load_profile: reader={reader_index}, card_image={card_image}")

        # Clean up existing connections to ensure fresh state
        pcsc_handler.cleanup_connections()

        # SELECT PersoBridge AID: 00 A4 04 00 05 F0 00 00 00 01 00
        select_cmd = '00A4040005F00000000100'
        select_resp = pcsc_handler.send_apdu(reader_index, select_cmd)
        logger.info(f"SELECT PersoBridge response: {select_resp}")

        if select_resp.get('sw') != '9000':
            return jsonify({
                'success': False,
                'error': 'PersoBridge application not found',
                'step': 'select',
                'response': select_resp
            }), 500

        # Convert card image name to hex
        card_image_str = str(card_image)
        if all(c in '0123456789ABCDEFabcdef' for c in card_image_str) and len(card_image_str) % 2 == 0:
            profile_hex = card_image_str.upper()
        else:
            profile_hex = card_image_str.encode('utf-8').hex().upper()

        lc = len(profile_hex) // 2
        if lc > 255:
            return jsonify({'error': 'card_image too long for single APDU'}), 400

        lc_hex = format(lc, '02X')
        # LOAD PROFILE: 80 E2 00 00 <LC> <profile_hex> 00
        load_cmd = f'80E20000{lc_hex}{profile_hex}00'
        logger.info(f"LOAD PROFILE command: {load_cmd}")
        load_resp = pcsc_handler.send_apdu(reader_index, load_cmd)
        logger.info(f"LOAD PROFILE response: {load_resp}")

        success = load_resp.get('sw') == '9000'
        return jsonify({
            'success': success,
            'select': select_resp,
            'load': load_resp,
            'card_image': card_image,
            'profile_hex': profile_hex
        })

    except Exception as e:
        logger.error(f"PersoBridge load error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/send_apdu', methods=['POST'])
def send_apdu():
    try:
        data = request.json
        reader_index = data.get('reader_index', 0)
        apdu_command = data.get('apdu')
        if not apdu_command:
            return jsonify({'error': 'No APDU provided'}), 400

        response = pcsc_handler.send_apdu(reader_index, apdu_command)
        parsed = tlv_parser.parse_response(response)

        return jsonify(parsed)
    except Exception as e:
        logger.error(f"APDU send error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/inapp/transaction', methods=['POST'])
def execute_inapp_transaction():
    try:
        transaction_config = request.json
        result = inapp_api.execute_transaction(transaction_config)
        return jsonify(result)
    except Exception as e:
        logger.error(f"In-app transaction error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/inapp/generate_cryptogram', methods=['POST'])
def generate_cryptogram():
    try:
        cryptogram_config = request.json
        result = inapp_api.calculate_3ds_cryptogram(cryptogram_config)
        return jsonify(result)
    except Exception as e:
        logger.error(f"Cryptogram generation error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/inapp/validate_cryptogram', methods=['POST'])
def validate_cryptogram():
    try:
        data = request.json
        cryptogram = data.get('cryptogram')
        transaction_data = data.get('transaction_data', {})
        result = inapp_api.validate_cryptogram(cryptogram, transaction_data)
        return jsonify(result)
    except Exception as e:
        logger.error(f"Cryptogram validation error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/results', methods=['GET'])
def get_results():
    global test_results, current_campaign
    try:
        # Get campaign name filter from query params
        campaign_filter = request.args.get('campaign_name', '')
        
        # Load historical results from file
        historical = TestCampaign.load_all_results()
        all_results = []
        
        # Flatten all results from historical campaigns
        for campaign in historical.get('campaigns', []):
            for result in campaign.get('results', []):
                # Apply campaign filter if specified
                if campaign_filter and result.get('campaign_name') != campaign_filter:
                    continue
                all_results.append(result)
        
        # Add current campaign results if running
        if current_campaign and hasattr(current_campaign, 'results'):
            for result in current_campaign.results:
                # Apply campaign filter if specified
                if campaign_filter and result.get('campaign_name') != campaign_filter:
                    continue
                # Avoid duplicates by checking campaign_id + test_name + start_time
                is_dup = any(
                    r.get('campaign_id') == result.get('campaign_id') and 
                    r.get('test_name') == result.get('test_name') and
                    r.get('start_time') == result.get('start_time')
                    for r in all_results
                )
                if not is_dup:
                    all_results.append(result)
        
        # Sort by start_time descending (most recent first)
        all_results.sort(key=lambda x: x.get('start_time', ''), reverse=True)
        
        # Calculate summary
        total = len(all_results)
        passed = len([r for r in all_results if r.get('status') == 'passed'])
        failed = len([r for r in all_results if r.get('status') == 'failed'])
        skipped = len([r for r in all_results if r.get('status') == 'skipped'])
        
        summary = {
            'total_tests': total,
            'passed_tests': passed,
            'failed_tests': failed,
            'skipped_tests': skipped,
            'success_rate': round((passed / total * 100), 1) if total > 0 else 0
        }
        
        return jsonify({'results': all_results, 'summary': summary})
    except Exception as e:
        logger.error(f"Results error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/export_results', methods=['GET'])
def export_results():
    try:
        format_type = request.args.get('format', 'csv')
        if format_type == 'csv':
            df = pd.DataFrame(test_results)
            buffer = io.StringIO()
            df.to_csv(buffer, index=False)
            buffer.seek(0)
            return send_file(
                io.BytesIO(buffer.getvalue().encode()),
                mimetype='text/csv',
                as_attachment=True,
                download_name=f'emv-test-results-{datetime.now().strftime("%Y%m%d")}.csv'
            )
        elif format_type == 'pdf' and REPORTLAB_AVAILABLE:
            buffer = io.BytesIO()
            p = canvas.Canvas(buffer, pagesize=letter)
            p.setFont("Helvetica", 12)
            p.drawString(100, 750, "EMV Test Results")
            p.drawString(100, 730, f"Generated: {datetime.now().isoformat()}")
            p.drawString(100, 710, f"Total Tests: {len(test_results)}")

            y = 690
            for result in test_results:
                p.drawString(100, y, f"Test: {result['test_name']} - Status: {result['status']}")
                y -= 20
                if y < 50:
                    p.showPage()
                    y = 750

            summary = current_campaign._generate_summary() if current_campaign else {}
            p.drawString(100, y - 20, "Summary:")
            p.drawString(100, y - 40, f"Passed: {summary.get('passed_tests', 0)}")
            p.drawString(100, y - 60, f"Failed: {summary.get('failed_tests', 0)}")
            p.drawString(100, y - 80, f"Success Rate: {summary.get('success_rate', 0)}%")
            p.save()
            buffer.seek(0)
            return send_file(
                buffer,
                mimetype='application/pdf',
                as_attachment=True,
                download_name=f'emv-test-results-{datetime.now().strftime("%Y%m%d")}.pdf'
            )
        else:
            return jsonify({'error': 'Unsupported format'}), 400
    except Exception as e:
        logger.error(f"Export error: {str(e)}")
        return jsonify({'error': str(e)}), 500

# SocketIO handlers
@socketio.on('connect')
def handle_connect():
    emit('status', {'message': 'Connected to EMV Testing Platform'})
    logger.info("Client connected via WebSocket")

@socketio.on('disconnect')
def handle_disconnect():
    logger.info("Client disconnected from WebSocket")

@socketio.on('start_perso_bridge')
def handle_start_perso_bridge(data):
    """
    Handle user confirmation that PersoBridge step is ready.
    NOTE: The actual SELECT + LOAD commands are already executed via /api/persobridge/load_profile
    This handler just signals the campaign thread to continue.
    """
    card_image = data.get('card_image')
    reader_index = data.get('reader_index', 0)
    action = data.get('action', 'start')

    logger.info(f"start_perso_bridge received: card_image={card_image}, action={action}")

    if action == 'skip':
        emit('perso_bridge_status', {
            'status': 'skipped',
            'card_image': card_image,
            'message': f'PersoBridge skipped for {card_image}'
        })
        # Signal campaign to continue
        if current_campaign:
            current_campaign.start_perso_queue.put({'action': 'skip', 'card_image': card_image})
        return

    # Commands already executed via /api/persobridge/load_profile - just signal queue
    emit('perso_bridge_status', {
        'status': 'success',
        'card_image': card_image,
        'message': f'PersoBridge confirmed for {card_image}'
    })
    
    # Signal campaign to continue
    if current_campaign:
        current_campaign.start_perso_queue.put({
            'action': 'start',
            'card_image': card_image,
            'reader_index': reader_index
        })

@socketio.on('card_ready')
def handle_card_ready(data):
    card_image = data.get('card_image')
    logger.info(f"Card ready confirmed for {card_image}")
    if current_campaign:
        current_campaign.card_ready_confirmed(card_image)

@socketio.on('card_load_completed')  # Legacy, but keep for compatibility
def handle_card_load_completed(data):
    card_image = data.get('card_image')
    logger.info(f"Card load completed for {card_image}")
    if current_campaign:
        current_campaign.card_load_completed(card_image)

@socketio.on('user_action')
def handle_user_action(data):
    """Handle user actions from wizard"""
    logger.info(f"User action received: {data.get('type')} - {data.get('action')}")
    if current_campaign:
        current_campaign.user_action_received(data)

@socketio.on('perso_complete')
def handle_perso_complete(data):
    """Handle personalization complete confirmation"""
    card_image = data.get('card_image')
    logger.info(f"Personalization complete confirmed for {card_image}")
    if current_campaign:
        current_campaign.card_ready_confirmed(card_image)
    emit('perso_complete_ack', {
        'card_image': card_image,
        'message': 'Personalization completion acknowledged'
    })

if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static', exist_ok=True)
    logger.info("Starting OneDTS SpectraSim...")
    socketio.run(app, host='127.0.0.1', port=8888, debug=True)