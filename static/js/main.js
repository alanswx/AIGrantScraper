// Main JavaScript functionality for Grant Scraper

// Auto-refresh functionality (global so it can be accessed from inline scripts)
window.autoRefreshInterval = null;

function startAutoRefresh(seconds = 30) {
    if (window.autoRefreshInterval) {
        clearInterval(window.autoRefreshInterval);
    }

    window.autoRefreshInterval = setInterval(() => {
        if (document.querySelector('.status-badge.status-pending')) {
            location.reload();
        }
    }, seconds * 1000);
}

// Format currency
function formatCurrency(amount) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 0,
        maximumFractionDigits: 0
    }).format(amount);
}

// Format date
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'long',
        day: 'numeric'
    });
}

// Calculate days until deadline
function daysUntilDeadline(deadline) {
    const now = new Date();
    const deadlineDate = new Date(deadline);
    const diffTime = deadlineDate - now;
    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
    return diffDays;
}

// Show notification
function showNotification(message, type = 'info') {
    const notification = document.createElement('div');
    notification.className = `alert alert-${type}`;
    notification.textContent = message;
    
    const container = document.querySelector('main.container');
    container.insertBefore(notification, container.firstChild);
    
    setTimeout(() => {
        notification.remove();
    }, 5000);
}

// Handle form submissions with AJAX
document.addEventListener('DOMContentLoaded', () => {
    // Set up auto-refresh if on sources page
    if (window.location.pathname === '/sources') {
        startAutoRefresh(30);
    }
    
    // Add current date to dashboard
    if (document.querySelector('.dashboard')) {
        window.now = new Date();
    }
    
    // Enhance deadline displays
    document.querySelectorAll('.deadline').forEach(cell => {
        const deadlineText = cell.textContent.trim();
        if (deadlineText && deadlineText !== 'Rolling' && deadlineText !== 'N/A') {
            const match = deadlineText.match(/\d{4}-\d{2}-\d{2}/);
            if (match) {
                const days = daysUntilDeadline(match[0]);
                if (days < 7 && days >= 0) {
                    cell.style.color = 'var(--warning-color)';
                    cell.style.fontWeight = 'bold';
                } else if (days < 0) {
                    cell.style.color = 'var(--danger-color)';
                }
            }
        }
    });
    
    // Add keyboard shortcuts
    document.addEventListener('keydown', (e) => {
        // Ctrl/Cmd + K for search
        if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
            e.preventDefault();
            const searchInput = document.querySelector('.search-input');
            if (searchInput) {
                searchInput.focus();
                searchInput.select();
            }
        }
        
        // Escape to close modals
        if (e.key === 'Escape') {
            const modals = document.querySelectorAll('.modal');
            modals.forEach(modal => {
                modal.style.display = 'none';
            });
        }
    });
    
    // Add loading states to buttons (excluding form submit buttons that have custom handlers)
    // Exclude: #addSourceForm buttons and .filter-form buttons
    document.querySelectorAll('button[type="submit"]:not(#addSourceForm button):not(.filter-form button)').forEach(button => {
        button.addEventListener('click', function() {
            if (!this.disabled) {
                const originalText = this.textContent;
                this.textContent = 'Loading...';
                this.disabled = true;

                // Re-enable after 5 seconds in case of error
                setTimeout(() => {
                    this.textContent = originalText;
                    this.disabled = false;
                }, 5000);
            }
        });
    });
});

// Export functions for use in templates
window.grantScraper = {
    formatCurrency,
    formatDate,
    daysUntilDeadline,
    showNotification,
    startAutoRefresh
};