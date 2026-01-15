#!/usr/bin/env python3
"""
Enhanced In-App API Handler for EMV Payment Testing Application
Manages merchant-initiated in-app transactions and cryptogram generation
"""

import logging
import json
import time
import requests
from datetime import datetime
from typing import Dict, List, Any, Optional
import base64
import secrets
import hashlib
import hmac

logger = logging.getLogger(__name__)

class InAppAPI:
    """Handles in-app transaction API calls and cryptogram generation"""

    def __init__(self, config: Dict[str, Any] = None):
        self.session = requests.Session()
        self.session.timeout = 30  # 30 second timeout

        # Default configuration
        self.config = {
            'base_url': 'https://api.testpayment.com/v1',
            'api_key': 'test_api_key_2024',
            'merchant_id': 'TEST_MERCHANT_001',
            'merchant_name': 'Test Merchant',
            'default_currency': 'USD',
            'default_amount': 100.00
        }

        if config:
            self.config.update(config)

    def execute_transaction(self, transaction_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute in-app transaction via payment SDK API

        Args:
            transaction_config: Transaction configuration data

        Returns:
            Transaction execution results
        """
        try:
            start_time = datetime.now()
            logger.info(f"Starting in-app transaction: {transaction_config.get('transaction_type', 'purchase')}")

            # Prepare transaction request
            request_data = self._prepare_transaction_request(transaction_config)

            # Determine API format and endpoint
            endpoint_config = self._get_endpoint_config(transaction_config)
            endpoint_url = endpoint_config['url']
            api_format = endpoint_config['format']

            # Execute based on format
            if api_format == 'tlv':
                response = self._execute_tlv_transaction(endpoint_url, request_data)
            else:  # Default to JSON
                response = self._execute_json_transaction(endpoint_url, request_data)

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            # Process response
            result = {
                'success': response.get('status_code', 0) in [200, 201],
                'status_code': response.get('status_code', 0),
                'duration_seconds': round(duration, 2),
                'request': {
                    'endpoint': endpoint_url,
                    'timestamp': start_time.isoformat(),
                    'data': request_data
                },
                'response': response,
                'cryptogram_analysis': self._analyze_cryptogram_response(response),
                'transaction_id': f"TXN_{int(start_time.timestamp())}",
                'processed_at': end_time.isoformat()
            }

            # Add validation results
            if result['success'] and 'cryptogram' in result['cryptogram_analysis']:
                cryptogram = result['cryptogram_analysis']['cryptogram']
                result['validation'] = self.validate_cryptogram(cryptogram, request_data)

            logger.info(f"In-app transaction completed in {duration:.2f}s (Status: {response.get('status_code', 'unknown')})")
            return result

        except Exception as e:
            logger.error(f"Error executing in-app transaction: {str(e)}", exc_info=True)
            return {
                'success': False,
                'error': f'Transaction execution error: {str(e)}',
                'duration_seconds': 0,
                'transaction_id': f"ERR_{int(time.time())}"
            }

    def _get_endpoint_config(self, transaction_config: Dict[str, Any]) -> Dict[str, str]:
        """Get endpoint configuration based on transaction data"""
        endpoint_url = transaction_config.get('endpoint_url', self.config['base_url'])
        api_format = transaction_config.get('api_format', 'json')

        # Determine format from URL if not specified
        if 'format' not in transaction_config:
            if 'tlv' in endpoint_url.lower():
                api_format = 'tlv'
            elif 'json' in endpoint_url.lower():
                api_format = 'json'

        # Ensure URL has protocol
        if not endpoint_url.startswith(('http://', 'https://')):
            endpoint_url = f"https://{endpoint_url}"

        return {
            'url': endpoint_url,
            'format': api_format
        }

    def _prepare_transaction_request(self, transaction_data: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare transaction request data with validation"""
        try:
            # Default transaction parameters
            defaults = {
                'amount': self.config['default_amount'],
                'currency': self.config['default_currency'],
                'transaction_type': 'purchase',
                'merchant_id': self.config['merchant_id'],
                'merchant_name': self.config['merchant_name'],
                'country_code': 'US',
                'unpredictable_number': self._generate_unpredictable_number(),
                'terminal_verification_results': '0000000000',
                'transaction_date': datetime.now().strftime('%y%m%d'),
                'transaction_time': datetime.now().strftime('%H%M%S'),
                'merchant_category_code': '5499',
                'pos_entry_mode': '051',
                'pos_condition_code': '00'
            }

            # Merge with provided data
            request_data = {**defaults, **transaction_data}

            # Validate required fields
            required_fields = ['amount', 'currency', 'merchant_id']
            for field in required_fields:
                if field not in request_data or request_data[field] is None:
                    raise ValueError(f"Missing required field: {field}")

            # Convert amount to proper format
            try:
                request_data['amount'] = float(request_data['amount'])
            except (ValueError, TypeError):
                raise ValueError(f"Invalid amount format: {request_data['amount']}")

            # Generate EMV data if not provided
            if 'emv_data' not in request_data:
                request_data['emv_data'] = self._generate_emv_data(request_data)

            # Generate 3DS data if required
            if transaction_data.get('use_3ds', False):
                request_data['3ds_data'] = self.generate_3ds_cryptogram(request_data)

            return request_data

        except Exception as e:
            logger.error(f"Error preparing transaction request: {str(e)}")
            raise

    def _execute_tlv_transaction(self, endpoint_url: str, request_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute TLV format transaction"""
        try:
            # Convert request data to TLV format
            tlv_data = self._create_transaction_tlv(request_data)

            headers = {
                'Content-Type': 'application/octet-stream',
                'Accept': 'application/octet-stream',
                'Authorization': f"Bearer {self.config.get('api_key', '')}",
                'X-Merchant-ID': request_data['merchant_id']
            }

            logger.debug(f"Sending TLV transaction to {endpoint_url}")
            response = self.session.post(
                endpoint_url,
                data=tlv_data,
                headers=headers,
                timeout=30
            )

            # Parse TLV response
            response_data = {
                'status_code': response.status_code,
                'headers': dict(response.headers),
                'raw_response': base64.b64encode(response.content).decode('ascii') if response.content else '',
                'response_size': len(response.content) if response.content else 0
            }

            # Parse TLV data if response is successful
            if response.status_code == 200 and response.content:
                response_data['tlv_data'] = self._parse_response_tlv(response.content)
            else:
                response_data['error'] = f"HTTP {response.status_code}: {response.reason}"

            return response_data

        except requests.exceptions.Timeout:
            logger.error("TLV transaction timeout")
            return {
                'status_code': 408,
                'error': 'Request timeout'
            }
        except requests.exceptions.ConnectionError:
            logger.error("TLV connection error")
            return {
                'status_code': 503,
                'error': 'Connection failed'
            }
        except Exception as e:
            logger.error(f"Error executing TLV transaction: {str(e)}")
            return {
                'status_code': 0,
                'error': f'TLV transaction error: {str(e)}'
            }

    def _execute_json_transaction(self, endpoint_url: str, request_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute JSON format transaction"""
        try:
            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': f"Bearer {self.config.get('api_key', '')}",
                'X-Merchant-ID': request_data['merchant_id']
            }

            # Prepare JSON payload
            json_payload = self._prepare_json_payload(request_data)

            logger.debug(f"Sending JSON transaction to {endpoint_url}")
            response = self.session.post(
                endpoint_url,
                json=json_payload,
                headers=headers,
                timeout=30
            )

            response_data = {
                'status_code': response.status_code,
                'headers': dict(response.headers),
                'response_size': len(response.content) if response.content else 0
            }

            try:
                if response.content:
                    response_data['json_data'] = response.json()
                else:
                    response_data['json_data'] = {}
            except json.JSONDecodeError:
                response_data['json_data'] = {
                    'raw_response': response.text,
                    'parse_error': 'Invalid JSON response'
                }
                response_data['error'] = 'JSON parse error'

            return response_data

        except requests.exceptions.Timeout:
            logger.error("JSON transaction timeout")
            return {
                'status_code': 408,
                'error': 'Request timeout'
            }
        except requests.exceptions.ConnectionError:
            logger.error("JSON connection error")
            return {
                'status_code': 503,
                'error': 'Connection failed'
            }
        except Exception as e:
            logger.error(f"Error executing JSON transaction: {str(e)}")
            return {
                'status_code': 0,
                'error': f'JSON transaction error: {str(e)}'
            }

    def _prepare_json_payload(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare JSON payload for transaction"""
        # Filter out internal fields and create clean payload
        internal_fields = ['emv_data', '3ds_data', 'unpredictable_number']

        payload = {}
        for key, value in request_data.items():
            if key not in internal_fields and not key.startswith('_'):
                payload[key] = value

        # Add EMV data if present
        if 'emv_data' in request_data:
            payload['emv_data'] = request_data['emv_data']

        # Add 3DS data if present
        if '3ds_data' in request_data and request_data['3ds_data'].get('success'):
            payload['3ds_auth_data'] = request_data['3ds_data']

        return payload

    def _create_transaction_tlv(self, request_data: Dict[str, Any]) -> bytes:
        """Create TLV data for transaction request following EMV specifications"""
        try:
            tlv_entries = []

            # Amount (Tag 0x9F02) - BCD format
            amount_cents = int(float(request_data['amount']) * 100)
            amount_bcd = self._int_to_bcd(amount_cents, 6)
            tlv_entries.append(self._create_tlv_entry(0x9F02, amount_bcd))

            # Currency (Tag 0x5F2A) - numeric
            currency_code = self._get_currency_code(request_data['currency'])
            currency_bytes = currency_code.to_bytes(2, byteorder='big')
            tlv_entries.append(self._create_tlv_entry(0x5F2A, currency_bytes))

            # Unpredictable Number (Tag 0x9F37) - 4 bytes binary
            un_bytes = bytes.fromhex(request_data['unpredictable_number'])
            tlv_entries.append(self._create_tlv_entry(0x9F37, un_bytes))

            # Terminal Verification Results (Tag 0x95) - 5 bytes
            tvr_bytes = bytes.fromhex(request_data['terminal_verification_results'].ljust(10, '0'))
            tlv_entries.append(self._create_tlv_entry(0x95, tvr_bytes))

            # Transaction Date (Tag 0x9A) - YYMMDD
            date_bytes = bytes.fromhex(request_data['transaction_date'])
            tlv_entries.append(self._create_tlv_entry(0x9A, date_bytes))

            # Transaction Time (Tag 0x9F21) - HHMMSS
            time_bytes = bytes.fromhex(request_data['transaction_time'])
            tlv_entries.append(self._create_tlv_entry(0x9F21, time_bytes))

            # Merchant Category Code (Tag 0x9F15) - 2 bytes
            mcc_bytes = bytes.fromhex(request_data.get('merchant_category_code', '5499'))
            tlv_entries.append(self._create_tlv_entry(0x9F15, mcc_bytes))

            # POS Entry Mode (Tag 0x9F39) - 1 byte
            pos_entry_bytes = bytes.fromhex(request_data.get('pos_entry_mode', '05'))
            tlv_entries.append(self._create_tlv_entry(0x9F39, pos_entry_bytes))

            # Combine all TLV entries
            tlv_data = b''.join(tlv_entries)

            logger.debug(f"Created TLV data: {tlv_data.hex().upper()}")
            return tlv_data

        except Exception as e:
            logger.error(f"Error creating transaction TLV: {str(e)}")
            raise

    def _int_to_bcd(self, number: int, num_bytes: int) -> bytes:
        """Convert integer to BCD format"""
        bcd_string = f"{number:0{num_bytes * 2}d}"
        return bytes.fromhex(bcd_string)

    def _create_tlv_entry(self, tag: int, value: bytes) -> bytes:
        """Create a single TLV entry following EMV specifications"""
        try:
            # Handle tag encoding (1, 2, or 3 bytes)
            if tag <= 0xFF:
                tag_bytes = tag.to_bytes(1, byteorder='big')
            elif tag <= 0xFFFF:
                tag_bytes = tag.to_bytes(2, byteorder='big')
            else:
                tag_bytes = tag.to_bytes(3, byteorder='big')

            # Handle length encoding
            length = len(value)
            if length < 128:
                length_bytes = length.to_bytes(1, byteorder='big')
            elif length < 256:
                length_bytes = b'\x81' + length.to_bytes(1, byteorder='big')
            else:
                length_bytes = b'\x82' + length.to_bytes(2, byteorder='big')

            return tag_bytes + length_bytes + value

        except Exception as e:
            logger.error(f"Error creating TLV entry for tag {tag:04X}: {str(e)}")
            raise

    def _parse_response_tlv(self, response_data: bytes) -> Dict[str, Any]:
        """Parse TLV response from payment SDK"""
        try:
            if not response_data:
                return {'error': 'No response data'}

            hex_data = response_data.hex().upper()
            parsed_tags = {}
            pos = 0

            # Parse TLV structure
            while pos < len(hex_data):
                try:
                    # Parse tag
                    tag_start = pos
                    tag_byte = int(hex_data[pos:pos+2], 16)

                    # Multi-byte tag handling
                    if (tag_byte & 0x1F) == 0x1F:
                        # Two-byte tag
                        tag = int(hex_data[pos:pos+4], 16)
                        pos += 4
                    else:
                        # Single-byte tag
                        tag = tag_byte
                        pos += 2

                    # Parse length
                    length_byte = int(hex_data[pos:pos+2], 16)
                    if length_byte < 128:
                        length = length_byte
                        pos += 2
                    else:
                        # Long form length
                        num_bytes = length_byte - 128
                        length = int(hex_data[pos+2:pos+2+num_bytes*2], 16)
                        pos += 2 + num_bytes * 2

                    # Extract value
                    value_hex = hex_data[pos:pos+length*2]
                    pos += length * 2

                    # Store parsed tag
                    tag_hex = f"{tag:04X}" if tag > 0xFF else f"{tag:02X}"
                    parsed_tags[tag_hex] = {
                        'value_hex': value_hex,
                        'value_ascii': self._hex_to_ascii(value_hex),
                        'length': length
                    }

                except (ValueError, IndexError) as e:
                    logger.warning(f"Error parsing TLV at position {pos}: {str(e)}")
                    break

            return {
                'hex_data': hex_data,
                'parsed_tags': parsed_tags,
                'raw_bytes': base64.b64encode(response_data).decode('ascii'),
                'parse_success': len(parsed_tags) > 0
            }

        except Exception as e:
            logger.error(f"Error parsing response TLV: {str(e)}")
            return {'error': f'Parse error: {str(e)}'}

    def _hex_to_ascii(self, hex_string: str) -> str:
        """Convert hex string to ASCII if possible"""
        try:
            bytes_data = bytes.fromhex(hex_string)
            return bytes_data.decode('ascii', errors='ignore')
        except:
            return ""

    def _generate_emv_data(self, request_data: Dict[str, Any]) -> str:
        """Generate EMV data for transaction"""
        try:
            emv_components = []

            # Amount (9F02)
            amount_cents = int(float(request_data['amount']) * 100)
            emv_components.append(f"9F02{amount_cents:012X}")

            # Currency (5F2A)
            currency_code = self._get_currency_code(request_data['currency'])
            emv_components.append(f"5F2A{currency_code:04X}")

            # Unpredictable Number (9F37)
            emv_components.append(f"9F37{request_data['unpredictable_number']}")

            # Terminal Verification Results (95)
            emv_components.append(f"95{request_data['terminal_verification_results']}")

            # Transaction Date (9A)
            emv_components.append(f"9A{request_data['transaction_date']}")

            # Transaction Time (9F21)
            emv_components.append(f"9F21{request_data['transaction_time']}")

            return ''.join(emv_components)

        except Exception as e:
            logger.error(f"Error generating EMV data: {str(e)}")
            return ""

    def _analyze_cryptogram_response(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze cryptogram generation response"""
        try:
            analysis = {
                'cryptogram_generated': False,
                'cryptogram_type': 'unknown',
                'cryptogram': None,
                'verification_needed': False,
                'response_analysis': {}
            }

            # Check TLV response
            if 'tlv_data' in response and 'parsed_tags' in response['tlv_data']:
                parsed_tags = response['tlv_data']['parsed_tags']

                # Application Cryptogram (9F26)
                if '9F26' in parsed_tags:
                    analysis['cryptogram_generated'] = True
                    analysis['cryptogram'] = parsed_tags['9F26']['value_hex']

                # Cryptogram Information Data (9F27)
                if '9F27' in parsed_tags:
                    cid = parsed_tags['9F27']['value_hex']
                    analysis['cryptogram_type'] = self._interpret_cryptogram_info(cid)
                    analysis['verification_needed'] = self._needs_verification(cid)

                # Application Transaction Counter (9F36)
                if '9F36' in parsed_tags:
                    analysis['atc'] = parsed_tags['9F36']['value_hex']

            # Check JSON response
            elif 'json_data' in response:
                json_data = response['json_data']

                if 'cryptogram' in json_data:
                    analysis['cryptogram_generated'] = True
                    analysis['cryptogram'] = json_data['cryptogram']

                if 'cryptogramType' in json_data:
                    analysis['cryptogram_type'] = json_data['cryptogramType']
                elif 'cryptogram_type' in json_data:
                    analysis['cryptogram_type'] = json_data['cryptogram_type']

                if 'requiresVerification' in json_data:
                    analysis['verification_needed'] = json_data['requiresVerification']
                elif 'verification_required' in json_data:
                    analysis['verification_needed'] = json_data['verification_required']

            return analysis

        except Exception as e:
            logger.error(f"Error analyzing cryptogram response: {str(e)}")
            return {'error': f'Analysis error: {str(e)}'}

    def _interpret_cryptogram_info(self, cid: str) -> str:
        """Interpret Cryptogram Information Data"""
        try:
            if not cid or len(cid) < 2:
                return "unknown"

            cid_byte = int(cid[:2], 16)
            cryptogram_type = (cid_byte >> 6) & 0x03

            types = {
                0: 'AAC (Application Authentication Cryptogram)',
                1: 'TC (Transaction Certificate)',
                2: 'ARQC (Authorisation Request Cryptogram)',
                3: 'ARPC (Authorisation Response Cryptogram)'
            }

            return types.get(cryptogram_type, 'unknown')

        except Exception as e:
            logger.warning(f"Error interpreting CID {cid}: {str(e)}")
            return "unknown"

    def _needs_verification(self, cid: str) -> bool:
        """Check if verification is needed based on CID"""
        try:
            if not cid or len(cid) < 2:
                return False

            cid_byte = int(cid[:2], 16)
            # Bit 5 indicates advice required
            return bool(cid_byte & 0x20)

        except Exception:
            return False

    def _generate_unpredictable_number(self) -> str:
        """Generate unpredictable number for transaction"""
        return secrets.token_hex(4).upper()

    def _get_currency_code(self, currency: str) -> int:
        """Get numeric currency code"""
        currency_codes = {
            'USD': 840, 'EUR': 978, 'GBP': 826, 'JPY': 392,
            'CAD': 124, 'AUD': 36, 'CHF': 756, 'CNY': 156,
            'SEK': 752, 'NOK': 578, 'MXN': 484, 'NZD': 554,
            'SGD': 702, 'HKD': 344, 'KRW': 410, 'TRY': 949,
            'INR': 356, 'BRL': 986, 'ZAR': 710
        }

        return currency_codes.get(currency.upper(), 840)  # Default to USD

    def test_api_connection(self, endpoint_url: str) -> Dict[str, Any]:
        """Test connection to payment SDK API"""
        try:
            if not endpoint_url.startswith(('http://', 'https://')):
                endpoint_url = f"https://{endpoint_url}"

            # Try a simple GET or HEAD request to test connectivity
            start_time = time.time()
            response = self.session.head(endpoint_url, timeout=10)
            response_time = time.time() - start_time

            return {
                'success': response.status_code < 500,
                'status_code': response.status_code,
                'response_time': round(response_time, 3),
                'message': f'Connection test completed in {response_time:.3f}s'
            }

        except requests.exceptions.ConnectTimeout:
            return {
                'success': False,
                'error': 'Connection timeout',
                'message': 'Unable to connect to endpoint within timeout period'
            }
        except requests.exceptions.ConnectionError:
            return {
                'success': False,
                'error': 'Connection failed',
                'message': 'Unable to establish connection to endpoint'
            }
        except Exception as e:
            return {
                'success': False,
                'error': f'Connection test error: {str(e)}'
            }

    def generate_3ds_cryptogram(self, transaction_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate 3DS cryptogram for authentication"""
        try:
            # Extract required data with validation
            pan = transaction_data.get('pan', '').replace(' ', '')
            amount = transaction_data.get('amount', 0)
            currency = transaction_data.get('currency', 'USD')
            card_expiry = transaction_data.get('card_expiry', '')

            if not all([pan, amount, currency, card_expiry]):
                return {
                    'success': False,
                    'error': 'Missing required 3DS data: pan, amount, currency, card_expiry'
                }

            # Validate PAN format
            if not pan.isdigit() or len(pan) < 13:
                return {
                    'success': False,
                    'error': 'Invalid PAN format'
                }

            # Generate 3DS authentication data
            authentication_data = {
                'cardNumber': pan,
                'cardExpiryDate': card_expiry,
                'purchaseAmount': int(float(amount) * 100),  # Amount in minor units
                'purchaseCurrency': self._get_currency_code(currency),
                'messageCategory': '01',  # Payment authentication
                'challengeIndicator': '01',  # No preference
                'deviceInfo': {
                    'browserAcceptHeader': 'text/html,application/xhtml+xml',
                    'browserUserAgent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    'browserLanguage': 'en-US',
                    'browserColorDepth': '24',
                    'browserScreenHeight': '1080',
                    'browserScreenWidth': '1920',
                    'browserTimezone': '-300',
                    'browserJavaEnabled': 'false'
                },
                'threeDSRequestorURL': 'https://testmerchant.com',
                'notificationURL': 'https://testmerchant.com/3ds/notification',
                'transactionId': f"3DS_{int(time.time())}",
                'timestamp': datetime.now().isoformat()
            }

            # Generate cryptogram
            cryptogram_result = self._calculate_3ds_cryptogram(authentication_data)

            if not cryptogram_result.get('success'):
                return cryptogram_result

            return {
                'success': True,
                'cryptogram': cryptogram_result['cryptogram'],
                'authentication_data': authentication_data,
                'generated_at': datetime.now().isoformat(),
                'cryptogram_type': '3DS'
            }

        except Exception as e:
            logger.error(f"Error generating 3DS cryptogram: {str(e)}")
            return {
                'success': False,
                'error': f'3DS cryptogram generation error: {str(e)}'
            }

    def _calculate_3ds_cryptogram(self, auth_data: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate 3DS cryptogram using proper cryptographic methods"""
        try:
            # Create message string from authentication data
            message_parts = [
                auth_data.get('cardNumber', ''),
                str(auth_data.get('purchaseAmount', 0)),
                str(auth_data.get('purchaseCurrency', 840)),
                auth_data.get('transactionId', ''),
                auth_data.get('timestamp', '')
            ]

            message = '|'.join(message_parts)

            # In a real implementation, you would use proper key management
            # and follow 3DS specification cryptographic methods
            secret_key = b'test_3ds_secret_key_2024'

            # Generate HMAC-SHA256
            cryptogram = hmac.new(
                secret_key,
                message.encode('utf-8'),
                hashlib.sha256
            ).hexdigest().upper()

            return {
                'success': True,
                'cryptogram': cryptogram,
                'algorithm': 'HMAC-SHA256'
            }

        except Exception as e:
            logger.error(f"Error calculating 3DS cryptogram: {str(e)}")
            return {
                'success': False,
                'error': f'Cryptogram calculation error: {str(e)}'
            }

    def validate_cryptogram(self, cryptogram: str, transaction_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate generated cryptogram"""
        try:
            validation_results = {
                'valid': False,
                'format_valid': False,
                'length_valid': False,
                'algorithm_supported': False,
                'checksum_valid': False,
                'details': {}
            }

            if not cryptogram:
                validation_results['error'] = 'Empty cryptogram'
                return validation_results

            # Check format (hexadecimal)
            if all(c in '0123456789ABCDEFabcdef' for c in cryptogram):
                validation_results['format_valid'] = True

            # Check length based on common cryptogram types
            cryptogram_length = len(cryptogram)
            if cryptogram_length in [8, 16, 32, 40, 64]:
                validation_results['length_valid'] = True
                validation_results['details']['length'] = cryptogram_length

                # Map lengths to possible algorithms
                length_algorithms = {
                    8: ['DES', '3DES'],
                    16: ['AES-128', 'ARQC'],
                    32: ['SHA-256', 'ARQC'],
                    40: ['Custom'],
                    64: ['SHA-512', 'HMAC-SHA256']
                }

                validation_results['details']['possible_algorithms'] = length_algorithms.get(
                    cryptogram_length, ['Unknown']
                )

            # Basic pattern validation
            if validation_results['format_valid'] and validation_results['length_valid']:
                validation_results['algorithm_supported'] = True

                # Simple checksum validation (count non-zero bytes)
                try:
                    cryptogram_bytes = bytes.fromhex(cryptogram)
                    non_zero_bytes = sum(1 for byte in cryptogram_bytes if byte != 0)
                    validation_results['checksum_valid'] = non_zero_bytes > 0
                    validation_results['details']['non_zero_bytes'] = non_zero_bytes
                except:
                    validation_results['checksum_valid'] = False

            # Overall validation
            validation_results['valid'] = (
                    validation_results['format_valid'] and
                    validation_results['length_valid'] and
                    validation_results['algorithm_supported']
            )

            return validation_results

        except Exception as e:
            logger.error(f"Error validating cryptogram: {str(e)}")
            return {
                'valid': False,
                'error': f'Validation error: {str(e)}'
            }