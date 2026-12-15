```bash
mkdir -p reports

# smoke test
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 5 -r 1 -t 30s --html reports/smoke.html

# baseline load
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 50 -r 5 -t 180s --html reports/baseline_load.html

# stress
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 200 -r 50 -t 60s --html reports/stress.html

# spike
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 500 -r 20 -t 10s --html reports/spike.html

# small burst
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 100 -r 25 -t 30s --html reports/small_burst.html

# bigger burst
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 200 -r 50 -t 30s --html reports/bigger_burst.html

# ramp-up
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 200 -r 5 -t 90s --html reports/ramp_up.html

# spike
locust -f performance/locustfile.py --headless -H http://127.0.0.1:8000 -u 200 -r 200 -t 30s --html reports/spike.html
```
