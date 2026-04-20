Set-Location "$PSScriptRoot\.."

Write-Host "Generating behavior data..."
.\.venv\Scripts\python.exe services\data_pipeline\generate_user_behavior_data.py

Write-Host "Preparing sequence dataset..."
.\.venv\Scripts\python.exe services\data_pipeline\prepare_sequences.py

Write-Host "Done. Start services with: docker compose up --build"
