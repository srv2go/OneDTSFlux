/**
 * OneDTS SpectraSim - Main JavaScript
 * Core functionality and shared utilities across all pages
 */

// Global application state
const AppState = {
    socket: null,
    connected: false,
    currentPage: 'dashboard',
    readers: [],
    activeCampaign: null,
    manifest: null,
    settings: {
        autoRefresh: true,
        theme: 'light',
        apiTimeout: 30000
    }
};

// Initialize application when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    initializeApp();
});

/**
 * Initialize the application
 */
function initializeApp() {
    console.log('Initializing OneDTS SpectraSim...');
    
    // Initialize Socket.IO connection
    initializeSocket();
    
    // Load saved settings
    loadSettings();
    
    // Initialize page-specific functionality
    initializePage();
    
    // Set up global event listeners
    setupGlobalEventListeners();
    
    // Start periodic status updates
    startStatusUpdates();
}

/**
 * Initialize Socket.IO connection
 */
function initializeSocket() {
    // Wait for Socket.IO to be available
    function tryConnect() {
        if (typeof io === 'undefined') {
            console.warn('Socket.IO not loaded yet, retrying...');
            setTimeout(tryConnect, 500);
            return;
        }

        try {
            AppState.socket = io('http://127.0.0.1:8888', {
                transports: ['websocket', 'polling'],
                reconnection: true,
                reconnectionAttempts: 10,
                timeout: 10000
            });

            AppState.socket.on('connect', () => {
                console.log('WebSocket connected');
                AppState.connected = true;
                updateConnectionStatus(true);
                showNotification('Connected to server', 'success');
            });

            AppState.socket.on('disconnect', () => {
                console.log('WebSocket disconnected');
                AppState.connected = false;
                updateConnectionStatus(false);
            });

            AppState.socket.on('connect_error', (err) => {
                console.warn('Socket connect error:', err.message);
                AppState.connected = false;
                updateConnectionStatus(false);
            });

            AppState.socket.on('status', handleStatusUpdate);
            AppState.socket.on('notification', handleGlobalNotification);

        } catch (error) {
            console.error('Socket init failed:', error);
        }
    }

    tryConnect();
}

/**
 * Initialize page-specific functionality
 */
function initializePage() {
    const path = window.location.pathname;
    
    if (path === '/' || path === '/index.html') {
        AppState.currentPage = 'dashboard';
        initializeDashboard();
    } else if (path.includes('/campaign')) {
        AppState.currentPage = 'campaign';
        initializeCampaign();
    } else if (path.includes('/manual')) {
        AppState.currentPage = 'manual';
        initializeManualTesting();
    } else if (path.includes('/inapp')) {
        AppState.currentPage = 'inapp';
        initializeInAppTesting();
    } else if (path.includes('/results')) {
        AppState.currentPage = 'results';
        initializeResults();
    }
}

/**
 * Set up global event listeners
 */
function setupGlobalEventListeners() {
    // Global keyboard shortcuts
    document.addEventListener('keydown', function(e) {
        // Ctrl/Cmd + R to refresh current view
        if ((e.ctrlKey || e.metaKey) && e.key === 'r') {
            e.preventDefault();
            refreshCurrentView();
        }
        
        // Escape key to close modals
        if (e.key === 'Escape') {
            closeAllModals();
        }
    });
    
    // Handle page visibility changes
    document.addEventListener('visibilitychange', function() {
        if (!document.hidden && AppState.settings.autoRefresh) {
            refreshCurrentView();
        }
    });
    
    // Global error handler
    window.addEventListener('error', function(e) {
        console.error('Global error:', e.error);
        showNotification('An unexpected error occurred', 'error');
    });
    
    // Handle offline/online status
    window.addEventListener('online', function() {
        showNotification('Connection restored', 'success');
        if (AppState.socket) {
            AppState.socket.connect();
        }
    });
    
    window.addEventListener('offline', function() {
        showNotification('Connection lost', 'error');
    });
}

/**
 * Initialize dashboard page
 */
function initializeDashboard() {
    console.log('Initializing dashboard...');
    
    // Load initial data
    loadSystemStatus();
    loadReaders();
    
    // Set up dashboard-specific event listeners
    const uploadZone = document.getElementById('upload-zone');
    const manifestFile = document.getElementById('manifest-file');
    
    if (uploadZone && manifestFile) {
        setupFileUpload(uploadZone, manifestFile);
    }
}

/**
 * Initialize campaign page
 */
function initializeCampaign() {
    console.log('Initializing campaign page...');
    // Campaign-specific initialization will be handled in campaign.html
}

/**
 * Initialize manual testing page
 */
function initializeManualTesting() {
    console.log('Initializing manual testing page...');
    // Manual testing initialization will be handled in manual.html
}

/**
 * Initialize in-app testing page
 */
function initializeInAppTesting() {
    console.log('Initializing in-app testing page...');
    // In-app testing initialization will be handled in inapp.html
}

/**
 * Initialize results page
 */
function initializeResults() {
    console.log('Initializing results page...');
    // Results page initialization will be handled in results.html
}

/**
 * Load and update system status
 */
async function loadSystemStatus() {
    try {
        const response = await fetch('/api/status');
        const status = await response.json();
        
        AppState.readers = status.readers || [];
        AppState.manifest = status.manifest_loaded ? true : false;
        
        updateStatusDisplay(status);
        
    } catch (error) {
        console.error('Error loading system status:', error);
        showNotification('Failed to load system status', 'error');
    }
}

/**
 * Load PC/SC readers
 */
async function loadReaders() {
    try {
        const response = await fetch('/api/readers');
        const data = await response.json();
        
        AppState.readers = data.readers || [];
        updateReadersDisplay(AppState.readers);
        
    } catch (error) {
        console.error('Error loading readers:', error);
        showNotification('Failed to load PC/SC readers', 'error');
    }
}

/**
 * Update connection status display
 */
function updateConnectionStatus(connected) {
    const statusElements = document.querySelectorAll('.connection-status, #connection-status');
    
    statusElements.forEach(element => {
        if (connected) {
            element.textContent = 'Connected';
            element.className = element.className.replace(/(^|\s)status-\S+/g, '') + ' status-connected';
        } else {
            element.textContent = 'Disconnected';
            element.className = element.className.replace(/(^|\s)status-\S+/g, '') + ' status-disconnected';
        }
    });
}

/**
 * Update system status display
 */
function updateStatusDisplay(status) {
    // Update reader count
    const readerCountElements = document.querySelectorAll('.reader-count, #reader-count');
    readerCountElements.forEach(element => {
        element.textContent = status.readers ? status.readers.length : 0;
    });
    
    // Update campaign status
    const campaignStatusElements = document.querySelectorAll('.campaign-status, #campaign-status');
    campaignStatusElements.forEach(element => {
        const hasActiveCampaign = status.active_campaign || false;
        element.textContent = hasActiveCampaign ? 'Active' : 'Inactive';
        element.className = element.className.replace(/(^|\s)status-\S+/g, '') + 
                           (hasActiveCampaign ? ' status-active' : ' status-inactive');
    });
    
    // Update manifest status
    const manifestStatusElements = document.querySelectorAll('.manifest-status, #manifest-status');
    manifestStatusElements.forEach(element => {
        const hasManifest = status.manifest_loaded || false;
        element.textContent = hasManifest ? 'Loaded' : 'Not Loaded';
        element.className = element.className.replace(/(^|\s)status-\S+/g, '') + 
                           (hasManifest ? ' status-loaded' : ' status-not-loaded');
    });
}

/**
 * Update readers display
 */
function updateReadersDisplay(readers) {
    const readersList = document.getElementById('readers-list');
    if (!readersList) return;
    
    if (readers.length === 0) {
        readersList.innerHTML = '<div class="no-readers">No PC/SC readers detected</div>';
        return;
    }
    
    let html = '';
    readers.forEach(reader => {
        html += `
            <div class="reader-item">
                <div class="reader-info">
                    <div class="reader-name">${escapeHtml(reader.name)}</div>
                    <div class="reader-status">
                        <span class="status-dot ${reader.card_present ? 'connected' : 'disconnected'}"></span>
                        ${reader.card_present ? 'Card Present' : 'No Card'}
                    </div>
                </div>
                <div class="reader-state">${escapeHtml(reader.state)}</div>
            </div>
        `;
    });
    
    readersList.innerHTML = html;
}

/**
 * Set up file upload functionality
 */
function setupFileUpload(uploadZone, fileInput) {
    // Click handler
    uploadZone.addEventListener('click', function() {
        fileInput.click();
    });
    
    // Drag and drop handlers
    uploadZone.addEventListener('dragover', function(e) {
        e.preventDefault();
        uploadZone.classList.add('dragover');
    });
    
    uploadZone.addEventListener('dragleave', function() {
        uploadZone.classList.remove('dragover');
    });
    
    uploadZone.addEventListener('drop', function(e) {
        e.preventDefault();
        uploadZone.classList.remove('dragover');
        
        const files = e.dataTransfer.files;
        if (files.length > 0 && files[0].type === 'application/json') {
            handleManifestUpload(files[0]);
        } else {
            showNotification('Please upload a JSON file', 'error');
        }
    });
    
    // File input change handler
    fileInput.addEventListener('change', function(e) {
        if (e.target.files.length > 0) {
            handleManifestUpload(e.target.files[0]);
        }
    });
}

/**
 * Handle manifest file upload
 */
async function handleManifestUpload(file) {
    try {
        const formData = new FormData();
        formData.append('file', file);
        
        showNotification('Uploading manifest...', 'info');
        
        const response = await fetch('/api/upload_manifest', {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (result.success) {
            AppState.manifest = result.manifest;
            showNotification('Manifest loaded successfully!', 'success');
            
            // Trigger manifest loaded event
            document.dispatchEvent(new CustomEvent('manifestLoaded', {
                detail: { manifest: result.manifest }
            }));
            
        } else {
            throw new Error(result.error);
        }
        
    } catch (error) {
        console.error('Manifest upload error:', error);
        showNotification('Failed to upload manifest: ' + error.message, 'error');
    }
}

/**
 * Show notification to user
 */
function showNotification(message, type = 'info', duration = 5000) {
    // Create notification element
    const notification = document.createElement('div');
    notification.className = `notification notification-${type}`;
    notification.innerHTML = `
        <div class="notification-content">${escapeHtml(message)}</div>
        <button class="notification-close" onclick="this.parentElement.remove()">&times;</button>
    `;
    
    // Add styles if not already present
    if (!document.querySelector('#notification-styles')) {
        const styles = document.createElement('style');
        styles.id = 'notification-styles';
        styles.textContent = `
            .notification {
                position: fixed;
                top: 20px;
                right: 20px;
                padding: 15px 20px;
                border-radius: 8px;
                color: white;
                z-index: 10000;
                max-width: 400px;
                box-shadow: 0 4px 6px rgba(0,0,0,0.1);
                animation: slideInRight 0.3s ease;
                display: flex;
                align-items: center;
                justify-content: space-between;
            }
            .notification-info { background: var(--secondary, #00d4ff); color: var(--primary, #1a2332); }
            .notification-success { background: var(--success, #28a745); }
            .notification-error { background: var(--error, #dc3545); }
            .notification-warning { background: var(--warning, #ffc107); color: var(--primary, #1a2332); }
            .notification-content { flex: 1; margin-right: 10px; }
            .notification-close { 
                background: none; 
                border: none; 
                color: inherit; 
                font-size: 1.2rem; 
                cursor: pointer; 
                padding: 0; 
                width: 20px; 
                height: 20px; 
                display: flex; 
                align-items: center; 
                justify-content: center; 
            }
            @keyframes slideInRight {
                from { transform: translateX(100%); opacity: 0; }
                to { transform: translateX(0); opacity: 1; }
            }
        `;
        document.head.appendChild(styles);
    }
    
    // Add to document
    let container = document.getElementById('notification-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'notification-container';
        container.style.position = 'fixed';
        container.style.top = '20px';
        container.style.right = '20px';
        container.style.zIndex = '10000';
        container.style.display = 'flex';
        container.style.flexDirection = 'column';
        container.style.gap = '10px';
        document.body.appendChild(container);
    }
    
    container.appendChild(notification);
    
    // Auto-remove after duration
    if (duration > 0) {
        setTimeout(() => {
            if (notification.parentElement) {
                notification.remove();
            }
        }, duration);
    }
    
    return notification;
}

/**
 * Handle status updates from server
 */
function handleStatusUpdate(data) {
    console.log('Status update:', data);
    // Update relevant parts of the UI based on status data
}

/**
 * Handle global notifications from server
 */
function handleGlobalNotification(data) {
    showNotification(data.message, data.type || 'info');
}

/**
 * Refresh current view
 */
function refreshCurrentView() {
    switch (AppState.currentPage) {
        case 'dashboard':
            loadSystemStatus();
            loadReaders();
            break;
        case 'campaign':
            // Campaign page will handle its own refresh
            break;
        case 'manual':
            // Manual testing page will handle its own refresh
            break;
        case 'inapp':
            // In-app testing page will handle its own refresh
            break;
        case 'results':
            // Results page will handle its own refresh
            break;
    }
}

/**
 * Start periodic status updates
 */
function startStatusUpdates() {
    if (AppState.settings.autoRefresh) {
        setInterval(() => {
            if (document.visibilityState === 'visible') {
                loadSystemStatus();
            }
        }, 30000); // Update every 30 seconds
    }
}

/**
 * Load saved settings from localStorage
 */
function loadSettings() {
    try {
        const saved = localStorage.getItem('emv-testing-settings');
        if (saved) {
            AppState.settings = { ...AppState.settings, ...JSON.parse(saved) };
        }
    } catch (error) {
        console.error('Error loading settings:', error);
    }
}

/**
 * Save settings to localStorage
 */
function saveSettings() {
    try {
        localStorage.setItem('emv-testing-settings', JSON.stringify(AppState.settings));
    } catch (error) {
        console.error('Error saving settings:', error);
    }
}

/**
 * Close all modals in the application
 */
function closeAllModals() {
    const modals = document.querySelectorAll('.modal');
    modals.forEach(modal => {
        modal.style.display = 'none';
    });
}

/**
 * Escape HTML to prevent XSS
 */
function escapeHtml(unsafe) {
    if (typeof unsafe !== 'string') return unsafe;
    return unsafe
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

/**
 * Format bytes to human readable format
 */
function formatBytes(bytes, decimals = 2) {
    if (bytes === 0) return '0 Bytes';
    
    const k = 1024;
    const dm = decimals < 0 ? 0 : decimals;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
}

/**
 * Format date for display
 */
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleString();
}

/**
 * Debounce function to limit how often a function can be called
 */
function debounce(func, wait, immediate) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            timeout = null;
            if (!immediate) func(...args);
        };
        const callNow = immediate && !timeout;
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
        if (callNow) func(...args);
    };
}

/**
 * Make API call with error handling
 */
async function apiCall(url, options = {}) {
    try {
        const response = await fetch(url, {
            headers: {
                'Content-Type': 'application/json',
                ...options.headers
            },
            ...options
        });
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        return await response.json();
        
    } catch (error) {
        console.error('API call failed:', error);
        showNotification(`API Error: ${error.message}`, 'error');
        throw error;
    }
}

/**
 * Validate APDU command format
 */
function validateApdu(apdu) {
    if (!apdu || typeof apdu !== 'string') {
        return { valid: false, error: 'APDU must be a string' };
    }
    
    // Remove spaces and convert to uppercase
    const cleanApdu = apdu.replace(/\s/g, '').toUpperCase();
    
    // Check if it's hexadecimal
    if (!/^[0-9A-F]+$/.test(cleanApdu)) {
        return { valid: false, error: 'APDU must contain only hexadecimal characters' };
    }
    
    // Check minimum length (4 bytes for header)
    if (cleanApdu.length < 8) {
        return { valid: false, error: 'APDU must be at least 4 bytes (8 hex characters)' };
    }
    
    // Check if length is even (complete bytes)
    if (cleanApdu.length % 2 !== 0) {
        return { valid: false, error: 'APDU must have even number of hex characters' };
    }
    
    return { valid: true, apdu: cleanApdu };
}

/**
 * Copy text to clipboard
 */
function copyToClipboard(text) {
    return new Promise((resolve, reject) => {
        if (navigator.clipboard && window.isSecureContext) {
            navigator.clipboard.writeText(text)
                .then(resolve)
                .catch(reject);
        } else {
            // Fallback for older browsers
            const textArea = document.createElement('textarea');
            textArea.value = text;
            textArea.style.position = 'fixed';
            textArea.style.left = '-999999px';
            textArea.style.top = '-999999px';
            document.body.appendChild(textArea);
            textArea.focus();
            textArea.select();
            
            try {
                document.execCommand('copy');
                resolve();
            } catch (error) {
                reject(error);
            }
            
            document.body.removeChild(textArea);
        }
    });
}

// Export functions to global scope for use in HTML files
window.AppState = AppState;
window.showNotification = showNotification;
window.escapeHtml = escapeHtml;
window.formatBytes = formatBytes;
window.formatDate = formatDate;
window.debounce = debounce;
window.apiCall = apiCall;
window.validateApdu = validateApdu;
window.copyToClipboard = copyToClipboard;