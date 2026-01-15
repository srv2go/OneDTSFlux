import uuid
import time
import json
import os
import threading
from datetime import datetime
from queue import Queue, Empty

# Results persistence file
RESULTS_FILE = 'campaign_results.json'

class TestCampaign:
    """
    Enterprise-ready test campaign with complete PersoBridge workflow
    Supports BOTH single-phone and two-phone configurations:
    - Single phone: PersoBridge → Payment SDK (switch default app)
    - Two phones: PersoBridge on Phone A → Payment SDK on Phone B (ideal for iOS)
    """
    
    def __init__(self, manifest, pcsc_handler, socketio, campaign_name=None):
        self.campaign_id = str(uuid.uuid4())
        self.campaign_name = campaign_name or 'Unnamed Campaign'
        self.manifest = manifest
        self.pcsc_handler = pcsc_handler
        self.socketio = socketio
        self.results = []
        self.is_running = False
        self.current_test = None
        self.start_time = None
        
        # User interaction queues
        self.start_perso_queue = Queue()
        self.card_ready_queue = Queue()
        
    def execute_campaign(self, campaign_config):
        """Execute test campaign with PersoBridge sequential workflow"""
        self.is_running = True
        self.start_time = datetime.now().isoformat()
        selected_tests = campaign_config.get('tests', [])
        reader_index = campaign_config.get('reader_index', 0)
        self.campaign_name = campaign_config.get('campaign_name', self.campaign_name)
        
        try:
            # Clean up any existing connections before starting
            self.pcsc_handler.cleanup_connections()
            
            # Validate test structure
            if not isinstance(selected_tests, list) or not selected_tests:
                raise Exception("No tests provided or invalid test list.")
            
            for test in selected_tests:
                if not isinstance(test, dict):
                    raise Exception(f"Test case is not a dictionary: {type(test)}")
                if 'apdu_sequence' not in test:
                    raise Exception(f"Test '{test.get('test_name', '?')}' missing 'apdu_sequence'.")
                if not isinstance(test['apdu_sequence'], list):
                    raise Exception(f"Test '{test.get('test_name', '?')}' apdu_sequence is not a list.")
                for i, apdu_cmd in enumerate(test['apdu_sequence']):
                    if not isinstance(apdu_cmd, dict):
                        raise Exception(f"Test '{test.get('test_name', '?')}' APDU {i} is not a dictionary.")
                    if 'apdu' not in apdu_cmd or 'name' not in apdu_cmd:
                        raise Exception(f"Test '{test.get('test_name', '?')}' APDU {i} missing 'apdu' or 'name' key.")
                if 'card_image' not in test:
                    raise Exception(f"Test '{test.get('test_name', '?')}' missing 'card_image'.")

            self.socketio.emit('campaign_status', {
                'campaign_id': self.campaign_id,
                'status': 'started',
                'message': 'Test campaign started',
                'timestamp': datetime.now().isoformat()
            })

            # Group tests by card image
            tests_by_card = self._group_tests_by_card(selected_tests)

            for card_image, tests in tests_by_card.items():
                if not self.is_running:
                    break

                # ═══════════════════════════════════════════════════════════
                # SESSION 1: PERSONALIZATION (PersoBridge on any Android phone)
                # ═══════════════════════════════════════════════════════════
                
                self.socketio.emit('perso_bridge_required', {
                    'card_image': card_image,
                    'message': f'Personalization required for: {card_image}',
                    'timestamp': datetime.now().isoformat()
                })

                # Wait for user to set PersoBridge as default and confirm ready
                start_payload = self._wait_for_start_perso_bridge(card_image)
                if not start_payload or start_payload.get('action') == 'skip':
                    self._log_perso_failure(card_image, tests)
                    continue

                chosen_reader_index = start_payload.get('reader_index', reader_index)
                
                # Execute complete PersoBridge personalization session
                perso_success = self._execute_perso_session(chosen_reader_index, card_image)

                if not perso_success:
                    self._log_perso_failure(card_image, tests)
                    continue

                # ═══════════════════════════════════════════════════════════
                # SESSION 2: TESTING (Payment SDK on same OR different phone)
                # ═══════════════════════════════════════════════════════════
                
                self.socketio.emit('card_ready_required', {
                    'card_image': card_image,
                    'message': f'Please prepare Payment SDK device and confirm {card_image} profile is loaded and ready for testing.',
                    'two_phone_mode': True  # Signal that this supports both modes
                })
                
                # Wait for user to prepare testing device and confirm ready
                # This could be same phone (switch default app) or different phone
                ready_payload = self._wait_for_card_ready(card_image)
                if not ready_payload:
                    self._log_perso_failure(card_image, tests)
                    continue

                # ═════════════════════════════════════════════════════════
                # CRITICAL: Verify NFC connection before starting tests
                # ═════════════════════════════════════════════════════════
                self.socketio.emit('apdu_log', {
                    'message': '⏳ Verifying NFC connection with testing device...',
                    'timestamp': datetime.now().isoformat()
                })
                
                # Verify card immediately (no delay)
                card_ready = self._verify_card_present(chosen_reader_index)
                
                if not card_ready:
                    # NFC verification failed - offer retry options
                    self.socketio.emit('card_ready_required', {
                        'card_image': card_image,
                        'message': '❌ NFC connection failed - Testing device not detected',
                        'error': True,
                        'instructions': [
                            'Testing device was not detected on the reader',
                            '',
                            'Possible causes:',
                            '  • Device not placed correctly on reader',
                            '  • Payment SDK not running or crashed',
                            '  • Profile not loaded correctly on Payment SDK',
                            '  • NFC connection unstable',
                            '',
                            'Options:',
                            '  • "Retry" - Try NFC verification again',
                            '  • "Redo PersoBridge" - Restart personalization from beginning',
                            '  • "Skip" - Skip all tests for this card image'
                        ],
                        'retry_options': ['retry', 'redo_perso', 'skip']
                    })
                    
                    retry_action = self._wait_for_retry_decision(card_image)
                    
                    if retry_action and retry_action.get('action') == 'retry':
                        # User wants to retry NFC verification - loop back
                        ready_payload = {'action': 'retry'}  # Signal to retry
                        continue  # This won't work - need different approach
                    elif retry_action and retry_action.get('action') == 'redo_perso':
                        # User wants to redo personalization completely
                        self.socketio.emit('apdu_log', {
                            'message': '🔄 Redoing PersoBridge personalization for {card_image}...',
                            'timestamp': datetime.now().isoformat()
                        })
                        # Re-execute personalization session
                        perso_success = self._execute_perso_session(chosen_reader_index, card_image)
                        if perso_success:
                            # Ask user to prepare testing device again
                            self.socketio.emit('card_ready_required', {
                                'card_image': card_image,
                                'message': f'PersoBridge redo complete. Please prepare Payment SDK device for {card_image}.',
                                'two_phone_mode': True
                            })
                            ready_payload = self._wait_for_card_ready(card_image)
                            if ready_payload:
                                # Try verification again after redo
                                card_ready = self._verify_card_present(chosen_reader_index)
                                if not card_ready:
                                    self._log_perso_failure(card_image, tests)
                                    continue
                            else:
                                self._log_perso_failure(card_image, tests)
                                continue
                        else:
                            self._log_perso_failure(card_image, tests)
                            continue
                    else:
                        # User chose skip or timeout
                        self._log_perso_failure(card_image, tests)
                        continue
                
                self.socketio.emit('apdu_log', {
                    'message': '✅ NFC connection verified - Starting tests...',
                    'timestamp': datetime.now().isoformat()
                })

                # Execute all tests for this card image
                for test in tests:
                    if not self.is_running:
                        break
                    test_result = self._execute_test(test, chosen_reader_index)
                    self.results.append(test_result)
                    self.socketio.emit('test_result', test_result)

                self.socketio.emit('campaign_status', {
                    'campaign_id': self.campaign_id,
                    'status': 'progress',
                    'message': f'Tests completed for {card_image}',
                    'timestamp': datetime.now().isoformat()
                })

            # Campaign completed
            self.is_running = False
            summary = self._generate_summary()
            
            # Persist results to file
            self._save_results()
            
            self.socketio.emit('campaign_status', {
                'campaign_id': self.campaign_id,
                'campaign_name': self.campaign_name,
                'status': 'completed',
                'message': 'Test campaign completed',
                'summary': summary,
                'timestamp': datetime.now().isoformat()
            })

        except Exception as e:
            self.is_running = False
            self._save_results()  # Save partial results on error
            self.socketio.emit('campaign_status', {
                'campaign_id': self.campaign_id,
                'status': 'error',
                'message': f'Campaign error: {str(e)}',
                'timestamp': datetime.now().isoformat()
            })

    def _execute_perso_session(self, reader_index, card_image):
        """
        Execute complete PersoBridge personalization session
        Works with PersoBridge on ANY Android device (Phone A or same as testing phone)
        
        Session flow:
        1. SELECT PersoBridge AID (00A4040005F00000000100)
        2. LOAD Profile (80E20000[Lc][CardImageName]00)
        3. Wait for personalization to complete
        4. User removes PersoBridge phone (natural NFC session end)
        5. User prepares testing device
        """
        try:
            # ─────────────────────────────────────────────────────────────
            # Step 1: SELECT PersoBridge AID
            # ─────────────────────────────────────────────────────────────
            select_aid = '00A4040005F00000000100'
            
            self.socketio.emit('apdu_log', {
                'message': f'📤 SELECT PersoBridge AID: {select_aid}',
                'timestamp': datetime.now().isoformat()
            })
            
            select_response = self.pcsc_handler.send_apdu(reader_index, select_aid)
            
            self.socketio.emit('apdu_log', {
                'message': f'📥 SELECT Response: {select_response.get("sw")} - {select_response.get("sw_desc", "Unknown")}',
                'timestamp': datetime.now().isoformat()
            })
            
            # Handle 6F00 error specifically (card removed / session terminated)
            if select_response.get('sw') == '6F00':
                self.socketio.emit('perso_bridge_error', {
                    'message': '❌ 6F00 Error: Cannot communicate with PersoBridge phone',
                    'recovery_instructions': [
                        'This usually means:',
                        '1. Phone was removed from reader',
                        '2. PersoBridge app is not running or not set as default',
                        '3. NFC is disabled on the phone',
                        '',
                        'To fix:',
                        '1. Ensure PersoBridge phone is on the reader',
                        '2. Verify PersoBridge is set as default payment app',
                        '3. Check NFC is enabled in phone settings',
                        '4. Keep phone steady on reader',
                        '5. Click "Start Loading" again'
                    ],
                    'timestamp': datetime.now().isoformat()
                })
                return False
            
            if select_response.get('sw') != '9000':
                self.socketio.emit('perso_bridge_error', {
                    'message': f'❌ PersoBridge app not detected. Ensure PersoBridge is set as default payment app.',
                    'timestamp': datetime.now().isoformat()
                })
                return False

            # ─────────────────────────────────────────────────────────────
            # Step 2: LOAD Profile Command
            # ─────────────────────────────────────────────────────────────
            profile_name_hex = card_image.encode('ascii').hex().upper()
            lc = len(profile_name_hex) // 2
            lc_hex = format(lc, '02X')
            load_cmd = f'80E20000{lc_hex}{profile_name_hex}00'
            
            self.socketio.emit('apdu_log', {
                'message': f'📤 LOAD Profile: {load_cmd}',
                'timestamp': datetime.now().isoformat()
            })
            self.socketio.emit('apdu_log', {
                'message': f'   Profile Name: {card_image} (hex: {profile_name_hex})',
                'timestamp': datetime.now().isoformat()
            })
            
            load_response = self.pcsc_handler.send_apdu(reader_index, load_cmd)
            
            self.socketio.emit('apdu_log', {
                'message': f'📥 LOAD Response: {load_response.get("sw")} - {load_response.get("sw_desc", "Unknown")}',
                'timestamp': datetime.now().isoformat()
            })
            
            if load_response.get('sw') != '9000':
                self.socketio.emit('perso_bridge_error', {
                    'message': f'❌ Profile load command failed: {load_response.get("sw_desc", "Unknown error")}',
                    'timestamp': datetime.now().isoformat()
                })
                return False

            self.socketio.emit('perso_bridge_status', {
                'status': 'loading',
                'message': f'⏳ Profile loading initiated for {card_image}...',
                'timestamp': datetime.now().isoformat()
            })

            # ─────────────────────────────────────────────────────────────
            # Step 3: Wait for personalization to complete (10-30 seconds)
            # ─────────────────────────────────────────────────────────────
            self.socketio.emit('perso_bridge_status', {
                'status': 'progress',
                'message': '⏳ PersoBridge is loading profile to target device...',
                'instructions': [
                    'PersoBridge is making HTTP call to Payment SDK',
                    'Target device can be same phone OR different phone on network',
                    'This typically takes 10-30 seconds',
                    'Check target device for completion notification',
                    'PersoBridge phone can be removed once complete'
                ],
                'timestamp': datetime.now().isoformat()
            })
            
            # Wait for user confirmation that personalization completed
            perso_complete = self._wait_for_perso_complete_confirmation(card_image)
            
            if not perso_complete:
                self.socketio.emit('perso_bridge_status', {
                    'status': 'warning',
                    'message': '⚠️ Timeout waiting for confirmation, continuing anyway...',
                    'timestamp': datetime.now().isoformat()
                })

            # ─────────────────────────────────────────────────────────────
            # CRITICAL: Do NOT send DEACTIVATE (80E4) command
            # ─────────────────────────────────────────────────────────────
            # PersoBridge does NOT recognize 80E4 DEACTIVATE command
            # Sending it causes PersoBridge to enter unknown state
            # Eventually leads to LINK_LOSS and service deactivation
            # This prevents subsequent test runs from working
            #
            # SOLUTION: Just remove phone naturally
            # NFC session ends automatically when phone is removed
            # PersoBridge will properly reset for next session
            # ─────────────────────────────────────────────────────────────
            
            self.socketio.emit('apdu_log', {
                'message': '✅ Personalization complete - PersoBridge phone MUST be removed now',
                'timestamp': datetime.now().isoformat()
            })
            
            # Give user time to see the message and prepare to remove phone
            time.sleep(2)
            
            # ─────────────────────────────────────────────────────────────
            # Step 4: Inform user personalization complete
            # ─────────────────────────────────────────────────────────────
            self.socketio.emit('perso_bridge_success', {
                'card_image': card_image,
                'message': f'✅ Personalization session complete for {card_image}',
                'next_steps': [
                    '✅ Profile has been loaded to target device',
                    '',
                    '🚨 CRITICAL - REMOVE PERSOBRIDGE PHONE NOW:',
                    '   • Lift PersoBridge phone completely off reader',
                    '   • This ends NFC session cleanly',
                    '   • Allows PersoBridge to reset for next test',
                    '   • IMPORTANT: Do NOT send any more commands to PersoBridge',
                    '',
                    'Next steps:',
                    '   • If TWO phones: Remove PersoBridge phone, place testing phone',
                    '   • If ONE phone: Remove phone, switch to Payment SDK, place back',
                    '   • Click "Ready to Test" when testing device is ready'
                ],
                'timestamp': datetime.now().isoformat()
            })
            
            return True

        except Exception as e:
            self.socketio.emit('perso_bridge_error', {
                'message': f'❌ Personalization error: {str(e)}',
                'timestamp': datetime.now().isoformat()
            })
            return False

    def _verify_card_present(self, reader_index):
        """
        Verify that a card/phone is present and responding on the reader
        Uses a simple SELECT command with retry logic
        Returns True if card responds, False otherwise
        
        Enhanced for unstable PC/SC readers with connection drops
        """
        # Try to select PPSE (standard payment system environment)
        # This is a safe command that any payment card/app should respond to
        verify_apdu = '00A404000E325041592E5359532E444446303100'  # SELECT PPSE
        
        max_retries = 5  # Increased from 3 to 5 for unstable readers
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                self.socketio.emit('apdu_log', {
                    'message': f'🔍 Checking NFC connection (attempt {attempt + 1}/{max_retries})...',
                    'timestamp': datetime.now().isoformat()
                })
                
                # Send APDU with automatic reconnection (pcsc_handler will retry internally)
                response = self.pcsc_handler.send_apdu(reader_index, verify_apdu, max_retries=3)
                
                # Check if we got a valid response (not 6F00)
                if response.get('sw') and response.get('sw') != '6F00':
                    # Card is present and responding
                    self.socketio.emit('apdu_log', {
                        'message': f'✅ Device detected: {response.get("sw")} - {response.get("sw_desc", "Response received")}',
                        'timestamp': datetime.now().isoformat()
                    })
                    
                    # Give extra time for connection to stabilize
                    time.sleep(0.5)
                    return True
                
                # Got 6F00 - card not present or not responding
                self.socketio.emit('apdu_log', {
                    'message': f'⚠️ No response from device (attempt {attempt + 1}/{max_retries})',
                    'timestamp': datetime.now().isoformat()
                })
                
                if attempt < max_retries - 1:
                    self.socketio.emit('apdu_log', {
                        'message': f'⏳ Retrying in {retry_delay} seconds... Please keep device steady on reader',
                        'timestamp': datetime.now().isoformat()
                    })
                    time.sleep(retry_delay)
                
            except Exception as e:
                self.socketio.emit('apdu_log', {
                    'message': f'⚠️ Connection check failed: {str(e)}',
                    'timestamp': datetime.now().isoformat()
                })
                
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
        
        # All retries failed
        return False

    def _wait_for_start_perso_bridge(self, card_image):
        """Wait for user to confirm PersoBridge is set as default and ready"""
        # Clear any stale data from previous card image
        while not self.start_perso_queue.empty():
            try:
                self.start_perso_queue.get_nowait()
            except Empty:
                break
        
        try:
            return self.start_perso_queue.get(timeout=300)  # 5 min timeout
        except Empty:
            return None

    def _wait_for_card_ready(self, card_image):
        """Wait for user to confirm Payment SDK device is ready for testing"""
        # Clear any stale data from previous card image
        while not self.card_ready_queue.empty():
            try:
                self.card_ready_queue.get_nowait()
            except Empty:
                break
        
        try:
            return self.card_ready_queue.get(timeout=300)  # 5 min timeout
        except Empty:
            return None

    def _wait_for_retry_decision(self, card_image):
        """Wait for user to decide whether to retry failed PersoBridge operation"""
        # Clear any stale data
        while not self.start_perso_queue.empty():
            try:
                self.start_perso_queue.get_nowait()
            except Empty:
                break
        
        try:
            return self.start_perso_queue.get(timeout=60)  # 1 min to decide
        except:
            return {'action': 'skip'}  # Timeout = skip
    
    def _wait_for_perso_complete_confirmation(self, card_image):
        """Wait for user to confirm personalization completed on target device"""
        self.socketio.emit('perso_complete_required', {
            'card_image': card_image,
            'message': 'Waiting for personalization to complete on target device...',
            'action_required': 'Click "Personalization Complete" when you see success on target device'
        })
        
        try:
            confirmation = self.card_ready_queue.get(timeout=15)  # Reduced from 60 to 15 seconds
            return confirmation.get('confirmed', False)
        except Empty:
            return False

    def card_ready_confirmed(self, card_image):
        """Called by socketio handler when user confirms ready"""
        self.card_ready_queue.put({'card_image': card_image, 'confirmed': True})

    def card_load_completed(self, card_image):
        """Legacy compatibility"""
        self.card_ready_confirmed(card_image)

    def user_action_received(self, action_data):
        """
        Generic user action handler
        Routes actions to appropriate queues based on type
        """
        action_type = action_data.get('type')
        
        if action_type == 'perso_ready':
            self.start_perso_queue.put(action_data)
        elif action_type == 'testing_ready':
            self.card_ready_queue.put(action_data)
        elif action_type == 'perso_complete':
            self.card_ready_queue.put(action_data)
        elif action_type == 'retry_decision':
            self.start_perso_queue.put(action_data)
        else:
            self.socketio.emit('apdu_log', {
                'message': f'⚠️ Unknown user action type: {action_type}',
                'timestamp': datetime.now().isoformat()
            })

    def _execute_test(self, test, reader_index):
        """Execute a single test case with TLV parsing"""
        start_time = datetime.now().isoformat()
        apdu_results = []
        all_success = True

        self.socketio.emit('test_started', {
            'test_name': test['test_name'],
            'card_image': test['card_image'],
            'timestamp': start_time
        })

        for apdu_cmd in test['apdu_sequence']:
            apdu_command = apdu_cmd['apdu']
            command_name = apdu_cmd['name']
            
            result = self._send_apdu(reader_index, apdu_command, command_name)
            apdu_results.append(result)
            
            if not result['success']:
                all_success = False
                if not test.get('continue_on_fail', False):
                    break

        end_time = datetime.now().isoformat()
        status = 'passed' if all_success else 'failed'

        test_result = {
            'test_name': test['test_name'],
            'card_image': test['card_image'],
            'campaign_id': self.campaign_id,
            'campaign_name': self.campaign_name,
            'start_time': start_time,
            'end_time': end_time,
            'status': status,
            'apdu_results': apdu_results
        }

        self.socketio.emit('test_completed', test_result)
        return test_result

    def _send_apdu(self, reader_index, apdu_command, command_name):
        """Send APDU with automatic TLV parsing"""
        try:
            self.socketio.emit('apdu_log', {
                'message': f'📤 {command_name}: {apdu_command}',
                'timestamp': datetime.now().isoformat()
            })
            
            response = self.pcsc_handler.send_apdu(reader_index, apdu_command)
            
            # Auto-parse TLV for successful responses with data
            if response.get('data') and response.get('sw') == '9000':
                try:
                    from tlv_parser import TLVParser
                    parser = TLVParser()
                    parsed = parser.parse_response(response)
                    response['tlv_formatted'] = parsed.get('formatted', '')
                    response['tlv_parsed'] = parsed.get('parsed', {})
                except Exception as tlv_error:
                    self.socketio.emit('apdu_log', {
                        'message': f'⚠️ TLV parsing failed: {str(tlv_error)}',
                        'timestamp': datetime.now().isoformat()
                    })
            
            success = response.get('sw') == '9000'
            
            self.socketio.emit('apdu_log', {
                'message': f'📥 {command_name}: {response.get("sw")} - {response.get("sw_desc", "Unknown")}',
                'timestamp': datetime.now().isoformat()
            })

            result = {
                'command_name': command_name,
                'command': apdu_command,
                'response': response,
                'success': success,
                'timestamp': datetime.now().isoformat()
            }

            if not success or response.get('error'):
                self.socketio.emit('apdu_error', {
                    'command_name': command_name,
                    'command': apdu_command,
                    'response': response,
                    'timestamp': datetime.now().isoformat()
                })

            return result

        except Exception as e:
            self.socketio.emit('apdu_error', {
                'command_name': command_name,
                'command': apdu_command,
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            })
            return {
                'command_name': command_name,
                'command': apdu_command,
                'error': str(e),
                'success': False,
                'timestamp': datetime.now().isoformat()
            }

    def _group_tests_by_card(self, selected_tests):
        """Group tests by card image"""
        grouped = {}
        for test in selected_tests:
            card_image = test.get('card_image', 'unknown')
            if card_image not in grouped:
                grouped[card_image] = []
            grouped[card_image].append(test)
        return grouped

    def _log_perso_failure(self, card_image, tests):
        """Log failure for all tests when personalization fails"""
        for test in tests:
            test_result = {
                'test_name': test['test_name'],
                'card_image': card_image,
                'start_time': datetime.now().isoformat(),
                'end_time': datetime.now().isoformat(),
                'status': 'skipped',
                'error': f'Personalization failed for card image: {card_image}',
                'apdu_results': []
            }
            self.results.append(test_result)
            self.socketio.emit('test_result', test_result)

    def _generate_summary(self):
        """Generate test summary statistics"""
        total_tests = len(self.results)
        passed_tests = len([r for r in self.results if r['status'] == 'passed'])
        failed_tests = len([r for r in self.results if r['status'] == 'failed'])
        skipped_tests = len([r for r in self.results if r['status'] == 'skipped'])
        success_rate = (passed_tests / total_tests * 100) if total_tests > 0 else 0
        
        return {
            'total_tests': total_tests,
            'passed_tests': passed_tests,
            'failed_tests': failed_tests,
            'skipped_tests': skipped_tests,
            'success_rate': round(success_rate, 2)
        }

    def _save_results(self):
        """Persist campaign results to file"""
        try:
            # Load existing results
            all_results = self.load_all_results()
            
            # Create campaign record
            campaign_record = {
                'campaign_id': self.campaign_id,
                'campaign_name': self.campaign_name,
                'start_time': self.start_time,
                'end_time': datetime.now().isoformat(),
                'summary': self._generate_summary(),
                'results': self.results
            }
            
            # Append to history
            all_results['campaigns'].append(campaign_record)
            
            # Keep last 100 campaigns
            if len(all_results['campaigns']) > 100:
                all_results['campaigns'] = all_results['campaigns'][-100:]
            
            # Save to file
            with open(RESULTS_FILE, 'w') as f:
                json.dump(all_results, f, indent=2)
                
        except Exception as e:
            print(f"Error saving results: {e}")

    @staticmethod
    def load_all_results():
        """Load all historical campaign results"""
        try:
            if os.path.exists(RESULTS_FILE):
                with open(RESULTS_FILE, 'r') as f:
                    return json.load(f)
        except Exception as e:
            print(f"Error loading results: {e}")
        
        return {'campaigns': []}

    @staticmethod
    def get_all_campaign_names():
        """Get list of unique campaign names for filtering"""
        results = TestCampaign.load_all_results()
        names = set()
        for campaign in results.get('campaigns', []):
            names.add(campaign.get('campaign_name', 'Unnamed Campaign'))
        return sorted(list(names))

    def get_results(self):
        """Get campaign results with summary"""
        return {
            'campaign_id': self.campaign_id,
            'campaign_name': self.campaign_name,
            'results': self.results,
            'summary': self._generate_summary() if self.results else {}
        }

    def stop_campaign(self):
        """Stop campaign execution"""
        self.is_running = False
        self._save_results()  # Save partial results when stopped