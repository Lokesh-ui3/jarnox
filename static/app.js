document.addEventListener('DOMContentLoaded', () => {
    // Current state
    let activeSymbol = null;
    let currentDays = 30;
    let stockChartInstance = null;
    
    // DOM Elements
    const companyList = document.getElementById('company-list');
    const blankState = document.getElementById('blank-state');
    const mainDashboard = document.getElementById('main-dashboard');
    const tickerEle = document.getElementById('current-ticker');
    
    const kpiHigh = document.getElementById('kpi-high');
    const kpiLow = document.getElementById('kpi-low');
    const kpiAvg = document.getElementById('kpi-avg');
    const kpiCurrent = document.getElementById('kpi-current');
    const kpiReturn = document.getElementById('kpi-return');
    
    const compareModalBtn = document.getElementById('compare-modal-btn');
    const compareModal = document.getElementById('compare-modal');
    const closeModalBtn = document.getElementById('close-modal-btn');
    const compareSym1 = document.getElementById('compare-sym1');
    const compareSym2 = document.getElementById('compare-sym2');
    const runCompareBtn = document.getElementById('run-compare-btn');
    const compareResults = document.getElementById('compare-results');
    const compareOutput = document.getElementById('compare-output');
    
    // Initialize
    fetchCompanies();
    setupFilters();
    
    // ------------------------------------
    // API Caching & Data Fetching
    // ------------------------------------
    async function fetchCompanies() {
        try {
            const res = await fetch('/companies');
            const data = await res.json();
            
            companyList.innerHTML = ''; // clear loading
            
            data.companies.forEach(symbol => {
                const li = document.createElement('li');
                li.textContent = symbol;
                li.dataset.symbol = symbol;
                li.addEventListener('click', () => selectCompany(symbol));
                companyList.appendChild(li);
                
                // Add to compare selects
                compareSym1.add(new Option(symbol, symbol));
                compareSym2.add(new Option(symbol, symbol));
            });
            
            if (data.companies.length > 1) {
                compareSym2.selectedIndex = 1;
            }
            
        } catch (error) {
            console.error('Error fetching companies:', error);
            companyList.innerHTML = '<li style="color:#ef4444">Failed to load API</li>';
        }
    }
    
    async function loadSummary(symbol) {
        try {
            const res = await fetch(`/summary/${symbol}`);
            if (!res.ok) throw new Error("No summary data");
            const data = await res.json();
            
            kpiHigh.textContent = `₹${data['52_week_high'].toFixed(2)}`;
            kpiLow.textContent = `₹${data['52_week_low'].toFixed(2)}`;
            kpiAvg.textContent = `₹${data.average_close.toFixed(2)}`;
            
        } catch (err) {
            console.error(err);
            kpiHigh.textContent = '--';
            kpiLow.textContent = '--';
            kpiAvg.textContent = '--';
        }
    }
    
    async function loadChartData(symbol, days) {
        try {
            const res = await fetch(`/data/${symbol}?days=${days}`);
            if (!res.ok) throw new Error("No historical data");
            const payload = await res.json();
            
            const records = payload.data;
            if (records.length === 0) return;
            
            // Render KPI for Current
            const latest = records[records.length - 1];
            kpiCurrent.textContent = `₹${latest.close_price.toFixed(2)}`;
            
            const dailyRet = (latest.daily_return * 100).toFixed(2);
            if (dailyRet >= 0) {
                kpiReturn.textContent = `▲ +${dailyRet}% today`;
                kpiReturn.style.color = 'var(--positive)';
            } else {
                kpiReturn.textContent = `▼ ${dailyRet}% today`;
                kpiReturn.style.color = 'var(--negative)';
            }
            
            // Load predictions
            let preds = [];
            try {
                const pRes = await fetch(`/predict/${symbol}`);
                if (pRes.ok) {
                    const pData = await pRes.json();
                    preds = pData.predictions;
                }
            } catch (e) {
                console.error("Failed to load predictions", e);
            }
            
            renderChart(records, preds);
            
        } catch (err) {
            console.error(err);
        }
    }
    
    // ------------------------------------
    // UI Interactions
    // ------------------------------------
    function selectCompany(symbol) {
        activeSymbol = symbol;
        
        // Update styling
        document.querySelectorAll('.company-list li').forEach(el => {
            el.classList.toggle('active', el.dataset.symbol === symbol);
        });
        
        // Toggle views
        blankState.style.display = 'none';
        mainDashboard.style.display = 'flex';
        
        tickerEle.textContent = symbol;
        
        // Fetch new data
        loadSummary(symbol);
        loadChartData(symbol, currentDays);
    }
    
    function setupFilters() {
        const btns = document.querySelectorAll('.filter-btn');
        btns.forEach(btn => {
            btn.addEventListener('click', (e) => {
                if (!activeSymbol) return;
                
                btns.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                
                currentDays = parseInt(btn.dataset.days);
                loadChartData(activeSymbol, currentDays);
            });
        });
    }
    
    // ------------------------------------
    // Charting with Chart.js
    // ------------------------------------
    function renderChart(data, predictions = []) {
        const canvas = document.getElementById('stockChart');
        const ctx = canvas.getContext('2d');
        
        // Destroy old instance
        if (stockChartInstance) {
            stockChartInstance.destroy();
        }
        
        // Map data
        const labels = data.map(d => d.date);
        const prices = data.map(d => d.close_price);
        
        // Prepare prediction dataset array parallel to main data
        let predData = Array(prices.length).fill(null);
        predData[prices.length - 1] = prices[prices.length - 1]; // Connect the prediction line to the last actual point
        
        if (predictions && predictions.length > 0) {
            predictions.forEach(p => {
                labels.push(p.date + ' (Pred)');
                predData.push(p.predicted_close);
            });
        }
        
        // Calculate dynamic colors based on trend
        const isPositiveTrend = prices[prices.length - 1] >= prices[0];
        const lineColor = isPositiveTrend ? '#10b981' : '#ef4444'; 
        
        // Create fancy gradient fill
        const gradient = ctx.createLinearGradient(0, 0, 0, 400);
        if (isPositiveTrend) {
            gradient.addColorStop(0, 'rgba(16, 185, 129, 0.4)');
            gradient.addColorStop(1, 'rgba(16, 185, 129, 0.0)');
        } else {
            gradient.addColorStop(0, 'rgba(239, 68, 68, 0.4)');
            gradient.addColorStop(1, 'rgba(239, 68, 68, 0.0)');
        }
        
        // Configure Chart.js generic defaults for dark mode
        Chart.defaults.color = '#94a3b8';
        Chart.defaults.font.family = "'Inter', sans-serif";
        
        const datasets = [{
            label: 'Close Price',
            data: prices,
            borderColor: lineColor,
            backgroundColor: gradient,
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 6,
            pointBackgroundColor: lineColor,
            fill: true,
            tension: 0.4 // Smooth bezier curves
        }];
        
        // Add Prediction Dataset if we have them
        if (predictions && predictions.length > 0) {
            datasets.push({
                label: 'AI Prediction (7 Days)',
                data: predData,
                borderColor: '#eab308', // Glowing yellow
                borderDash: [5, 5],
                borderWidth: 2,
                pointRadius: 0,
                pointHoverRadius: 6,
                pointBackgroundColor: '#eab308',
                fill: false,
                tension: 0.4
            });
        }
        
        stockChartInstance = new Chart(ctx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: datasets
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    mode: 'index',
                    intersect: false,
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: '#1e293b',
                        titleColor: '#f8fafc',
                        bodyColor: '#f8fafc',
                        borderColor: '#334155',
                        borderWidth: 1,
                        padding: 12,
                        displayColors: false,
                        callbacks: {
                            label: (context) => `₹${context.parsed.y.toFixed(2)}`
                        }
                    }
                },
                scales: {
                    x: {
                        grid: {
                            color: 'rgba(51, 65, 85, 0.5)',
                            drawBorder: false
                        },
                        ticks: { maxTicksLimit: 8 }
                    },
                    y: {
                        grid: {
                            color: 'rgba(51, 65, 85, 0.5)',
                            drawBorder: false
                        },
                        ticks: {
                            callback: (value) => '₹' + value
                        }
                    }
                }
            }
        });
    }
    
    // ------------------------------------
    // Compare Modal Logic
    // ------------------------------------
    compareModalBtn.addEventListener('click', () => {
        compareModal.style.display = 'flex';
        compareResults.style.display = 'none'; // reset previous run
    });
    
    closeModalBtn.addEventListener('click', () => {
        compareModal.style.display = 'none';
    });
    
    runCompareBtn.addEventListener('click', async () => {
        const s1 = compareSym1.value;
        const s2 = compareSym2.value;
        if (s1 === s2) return alert("Select two different companies to compare.");
        
        try {
            runCompareBtn.textContent = 'Fighting...';
            const res = await fetch(`/compare?symbol1=${s1}&symbol2=${s2}`);
            if(!res.ok) throw new Error("Comparison failed");
            const payload = await res.json();
            
            const [data1, data2] = payload.comparison;
            
            let html = `<div style="display:flex; justify-content:space-between; text-align:center;">`;
            html += `<div style="flex:1;"><h3>${data1.symbol}</h3><p style="color: ${data1.performance_percent >= 0 ? 'var(--positive)' : 'var(--negative)'}; font-size: 1.25rem; margin-top:5px;">${data1.performance_percent}%</p></div>`;
            html += `<div style="flex:1;"><h3>${data2.symbol}</h3><p style="color: ${data2.performance_percent >= 0 ? 'var(--positive)' : 'var(--negative)'}; font-size: 1.25rem; margin-top:5px;">${data2.performance_percent}%</p></div>`;
            html += `</div>`;
            html += `<div class="compare-winner">Winner: 🏆 ${payload.winner}</div>`;
            
            compareOutput.innerHTML = html;
            compareResults.style.display = 'block';
        } catch(e) {
            console.error(e);
            compareOutput.innerHTML = `<p style="color: var(--negative);">Error fetching comparison.</p>`;
            compareResults.style.display = 'block';
        } finally {
            runCompareBtn.textContent = 'Fight!';
        }
    });
});
