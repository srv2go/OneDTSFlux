import threading
from datetime import datetime
import time
import logging

try:
    from smartcard.scard import *
    from smartcard.util import toHexString, toBytes
    PCSC_AVAILABLE = True
except ImportError:
    PCSC_AVAILABLE = False
    logging.warning("pyscard not available - using simulation mode")

logger = logging.getLogger(__name__)

class PCSCHandler:
    def __init__(self, socketio=None, poll_interval=2):
        self.readers = []
        self.connections = {}
        self.lock = threading.Lock()
        self.context = None
        self.socketio = socketio
        self.poll_interval = poll_interval
        self._stop_polling = threading.Event()
        self._on_readers_changed = None
        self._poll_thread = threading.Thread(target=self._poll_readers, daemon=True)
        self._poll_thread.start()

    def set_on_readers_changed(self, callback):
        self._on_readers_changed = callback

    def set_socketio(self, socketio):
        self.socketio = socketio

    def _poll_readers(self):
        prev_state = []
        while not self._stop_polling.is_set():
            try:
                current = self.get_readers()
                def reader_key(r):
                    return (r['name'], r.get('card_present'), r.get('atr'), r.get('protocol'))
                current_state = [reader_key(r) for r in current]
                if current_state != prev_state:
                    prev_state = current_state
                    if self.socketio:
                        self.socketio.emit('readers_updated', {'readers': current})
                    if self._on_readers_changed:
                        self._on_readers_changed(current)
            except Exception:
                pass
            time.sleep(self.poll_interval)

    def get_current_readers(self):
        return self.readers

    def stop_polling(self):
        self._stop_polling.set()

    def establish_context(self):
        try:
            if PCSC_AVAILABLE:
                hresult, self.context = SCardEstablishContext(SCARD_SCOPE_USER)
                if hresult != SCARD_S_SUCCESS:
                    logger.warning("Failed to establish PC/SC context")
                    self.context = None
            else:
                logger.info("Running in simulation mode - no actual PC/SC access")
        except Exception as e:
            logger.error(f"Context establishment error: {e}")
            self.context = None

    def get_readers(self):
        try:
            if PCSC_AVAILABLE:
                self.establish_context()
            real_readers = []
            if PCSC_AVAILABLE and self.context:
                hresult, readers = SCardListReaders(self.context, [])
                if hresult == SCARD_S_SUCCESS and readers:
                    for reader in readers:
                        real_readers.append({
                            'name': reader,
                            'state': 'unknown',
                            'card_present': None,
                            'protocol': None,
                            'atr': None
                        })
            if not real_readers:
                real_readers = self._get_simulated_readers()
            self.readers = real_readers
            return real_readers
        except Exception as e:
            logger.error(f"Error getting readers: {e}")
            return self._get_simulated_readers()

    def _get_simulated_readers(self):
        return [
            {
                'name': 'ACS ACR1281 1S Dual Reader 0',
                'state': 'ready',
                'card_present': True,
                'protocol': 'T=1',
                'atr': '3B8F8001804F0CA0000003060300030000000068',
                'simulated': True
            },
            {
                'name': 'Identiv uTrust 4701 F CL Reader 0',
                'state': 'ready',
                'card_present': False,
                'protocol': 'T=CL',
                'atr': None,
                'simulated': True
            }
        ]

    def connect_reader(self, reader_index):
        """
        Connect to reader with automatic retry on failure
        """
        max_retries = 3
        retry_delay = 0.5
        
        for attempt in range(max_retries):
            try:
                if not PCSC_AVAILABLE or not self.context:
                    return self._simulate_connection(reader_index)
                    
                if 0 <= reader_index < len(self.readers):
                    reader_name = self.readers[reader_index]['name']
                    
                    # Try to connect
                    hresult, hcard, dwActiveProtocol = SCardConnect(
                        self.context,
                        reader_name,
                        SCARD_SHARE_SHARED,
                        SCARD_PROTOCOL_T0 | SCARD_PROTOCOL_T1
                    )
                    
                    if hresult == SCARD_S_SUCCESS:
                        connection_id = f"reader_{reader_index}_{int(time.time() * 1000)}"
                        self.connections[connection_id] = {
                            'handle': hcard,
                            'protocol': dwActiveProtocol,
                            'reader_index': reader_index,
                            'connected_at': datetime.now()
                        }
                        logger.info(f"Connected to reader {reader_name} (attempt {attempt + 1})")
                        return connection_id
                    else:
                        error_msg = SCardGetErrorMessage(hresult)
                        logger.warning(f"Connection attempt {attempt + 1} failed: {error_msg}")
                        
                        if attempt < max_retries - 1:
                            time.sleep(retry_delay)
                            # Re-establish context for next attempt
                            self.establish_context()
                        else:
                            raise Exception(f"Failed to connect after {max_retries} attempts: {error_msg}")
                else:
                    raise Exception("Invalid reader index")
                    
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Connection attempt {attempt + 1} error: {e}, retrying...")
                    time.sleep(retry_delay)
                else:
                    logger.error(f"Connection error after {max_retries} attempts: {e}")
                    raise Exception(f"Failed to connect to reader: {str(e)}")

    def _simulate_connection(self, reader_index):
        connection_id = f"sim_reader_{reader_index}_{int(time.time())}"
        self.connections[connection_id] = {
            'reader_index': reader_index,
            'connected_at': datetime.now(),
            'simulated': True
        }
        return connection_id

    def send_apdu(self, reader_index, apdu_command, max_retries=3):
        """
        Send APDU with automatic reconnection on connection loss
        
        Args:
            reader_index: Index of the reader to use
            apdu_command: APDU command as hex string
            max_retries: Maximum number of retry attempts (default: 3)
        """
        readers = self.get_readers()
        if not (0 <= reader_index < len(readers)):
            return {
                'data': '',
                'sw': '6F00',
                'sw_desc': f'Invalid reader index: {reader_index}',
                'raw': '',
                'error': f'Invalid reader index: {reader_index}'
            }

        reader = readers[reader_index]
        is_simulated = reader.get('simulated', False) or not PCSC_AVAILABLE

        if is_simulated:
            if not PCSC_AVAILABLE:
                logger.warning("pyscard not available - using simulation mode for APDU")
            else:
                logger.info(f"Simulated reader selected: {reader.get('name')}")
            return self._simulate_apdu_response(apdu_command)

        last_error = None
        
        for attempt in range(max_retries):
            try:
                apdu_bytes = toBytes(apdu_command)
                
                # Find or create connection
                connection_id = None
                for conn_id, conn in list(self.connections.items()):
                    if conn.get('reader_index') == reader_index and not conn.get('simulated'):
                        connection_id = conn_id
                        break
                
                # If no connection or previous attempt failed, establish new connection
                if not connection_id or attempt > 0:
                    # Clean up old connection if it exists
                    if connection_id:
                        try:
                            self.disconnect_reader(connection_id)
                        except:
                            pass
                    
                    # Wait a bit before reconnecting
                    if attempt > 0:
                        time.sleep(0.3)
                    
                    connection_id = self.connect_reader(reader_index)

                connection = self.connections.get(connection_id)
                if not connection:
                    raise Exception("Failed to establish connection")
                    
                hcard = connection['handle']
                protocol = connection['protocol']

                # Send APDU
                hresult, response = SCardTransmit(hcard, protocol, apdu_bytes)

                if hresult == SCARD_S_SUCCESS:
                    response_hex = toHexString(response)
                    sw1 = response[-2] if len(response) >= 2 else 0
                    sw2 = response[-1] if len(response) >= 1 else 0
                    status_word = f"{sw1:02X}{sw2:02X}"
                    
                    result = {
                        'data': toHexString(response[:-2]) if len(response) > 2 else '',
                        'sw': status_word,
                        'sw_desc': self._get_sw_description(status_word),
                        'raw': response_hex
                    }
                    
                    # Success! Return result
                    if attempt > 0:
                        logger.info(f"APDU successful on attempt {attempt + 1}")
                    return result
                    
                else:
                    error_msg = SCardGetErrorMessage(hresult)
                    last_error = f"Transmit failed: {error_msg}"
                    logger.warning(f"APDU attempt {attempt + 1} failed: {last_error}")
                    
                    # If Resource Manager shut down, re-establish context
                    if "shut down" in error_msg.lower() or "invalid handle" in error_msg.lower():
                        logger.warning("Resource Manager shut down, re-establishing context...")
                        self.establish_context()
                        # Clear all connections since context changed
                        self.connections.clear()
                        continue
                    
                    # If this is a connection error, we'll retry
                    if "removed" in error_msg.lower() or "reset" in error_msg.lower() or "not functioning" in error_msg.lower():
                        logger.info("Card connection lost, will retry...")
                        continue
                    else:
                        # Other errors might not be retriable
                        return {
                            'data': '',
                            'sw': '6F00',
                            'sw_desc': last_error,
                            'raw': '',
                            'error': last_error
                        }
                        
            except Exception as e:
                last_error = str(e)
                logger.warning(f"APDU attempt {attempt + 1} exception: {last_error}")
                
                # If context-related error, re-establish
                if "context" in str(e).lower() or "invalid" in str(e).lower():
                    logger.warning("Context error detected, re-establishing...")
                    self.establish_context()
                    self.connections.clear()
                
                # Clean up failed connection
                if connection_id and connection_id in self.connections:
                    try:
                        self.disconnect_reader(connection_id)
                    except:
                        pass
                
                # If this is the last attempt, return error
                if attempt >= max_retries - 1:
                    break
                
                # Otherwise wait and retry
                time.sleep(0.5)
        
        # All retries failed
        return {
            'data': '',
            'sw': '6F00',
            'sw_desc': f'APDU failed after {max_retries} attempts: {last_error}',
            'raw': '',
            'error': f'Failed after {max_retries} attempts: {last_error}'
        }

    def _simulate_apdu_response(self, apdu_command):
        time.sleep(0.1)
        if "A404000E325041592E5359532E4444463031" in apdu_command:
            return {
                'data': '6F2A840E325041592E5359532E4444463031A518BF0C1561134F08A00000000310108701015F2D02656E',
                'sw': '9000',
                'sw_desc': 'Success',
                'raw': '6F2A840E325041592E5359532E4444463031A518BF0C1561134F08A00000000310108701015F2D02656E9000'
            }
        elif "A4040007A0000000031010" in apdu_command:
            return {
                'data': '6F4C8407A0000000031010A541500A564953412044454249548701015F2D02656E9F1101019F120A564953412044454249548705A0000000039F38099F66049F02069F03069F1A029F15029F160F9F4E0D4D45524348414E54204E414D45',
                'sw': '9000',
                'sw_desc': 'Success',
                'raw': '6F4C8407A0000000031010A541500A564953412044454249548701015F2D02656E9F1101019F120A564953412044454249548705A0000000039F38099F66049F02069F03069F1A029F15029F160F9F4E0D4D45524348414E54204E414D459000'
            }
        elif "80A80000" in apdu_command:
            return {
                'data': '778199029000710E5F2A0208409F360200019F260800000000000000009F100706010A03A4B8009F6E0420700000',
                'sw': '9000',
                'sw_desc': 'Success',
                'raw': '778199029000710E5F2A0208409F360200019F260800000000000000009F100706010A03A4B8009F6E04207000009000'
            }
        elif "00B201" in apdu_command:
            return {
                'data': '70185F24032212315F25031701015F280208409F0702FF009F0802008C9F0D05B8648C84009F0E0500000000009F0F05B864FC98009F420209999F4D020B0A',
                'sw': '9000',
                'sw_desc': 'Success',
                'raw': '70185F24032212315F25031701015F280208409F0702FF009F0802008C9F0D05B8648C84009F0E0500000000009F0F05B864FC98009F420209999F4D020B0A9000'
            }
        elif "80CA9F36" in apdu_command:
            return {
                'data': '9F36020001',
                'sw': '9000',
                'sw_desc': 'Success',
                'raw': '9F360200019000'
            }
        else:
            return {
                'data': '',
                'sw': '9000',
                'sw_desc': 'Success',
                'raw': '9000'
            }

    def _get_sw_description(self, status_word):
        sw_descriptions = {
            '9000': 'Success',
            '6300': 'Authentication failed',
            '6A82': 'File not found',
            '6A86': 'Incorrect parameters',
            '6985': 'Conditions not satisfied',
            '6983': 'Authentication method blocked',
            '6700': 'Wrong length',
            '6B00': 'Wrong parameters',
            '6D00': 'Instruction not supported',
            '6E00': 'Class not supported',
            '6F00': 'Unknown error'
        }
        return sw_descriptions.get(status_word, 'Unknown status')

    def disconnect_reader(self, connection_id):
        try:
            if connection_id in self.connections:
                connection = self.connections[connection_id]
                if not connection.get('simulated') and 'handle' in connection:
                    try:
                        SCardDisconnect(connection['handle'], SCARD_LEAVE_CARD)
                    except:
                        pass  # Ignore disconnect errors
                del self.connections[connection_id]
                logger.info(f"Disconnected reader {connection_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"Disconnection error: {e}")
            return False

    def cleanup_connections(self):
        """Clean up all active connections - useful before starting new operations"""
        try:
            logger.info(f"Cleaning up {len(self.connections)} active connections")
            for connection_id in list(self.connections.keys()):
                try:
                    self.disconnect_reader(connection_id)
                except:
                    pass
            self.connections.clear()
            # Re-establish context to ensure clean state
            self.establish_context()
            logger.info("Connection cleanup complete")
        except Exception as e:
            logger.error(f"Cleanup error: {e}")

    def __del__(self):
        try:
            self._stop_polling.set()
            if self.context and PCSC_AVAILABLE:
                for connection_id in list(self.connections.keys()):
                    self.disconnect_reader(connection_id)
                SCardReleaseContext(self.context)
        except:
            pass