$ErrorActionPreference = "Stop"
$tokenResponse = Invoke-RestMethod -Uri "http://localhost:8000/api/v1/auth/login" -Method Post -Body "username=admin&password=CambiaEstaContrasena2025!" -ContentType "application/x-www-form-urlencoded"
$TOKEN = $tokenResponse.access_token

Write-Host "TEST 2: Estructura token"
Write-Host "token_type: $($tokenResponse.token_type), expires_in: $($tokenResponse.expires_in), user_id: $($tokenResponse.user_info.id), rol: $($tokenResponse.user_info.rol_nombre)"

Write-Host "TEST 3: Perfil con token"
$profile = Invoke-RestMethod -Uri "http://localhost:8000/api/v1/auth/me" -Headers @{Authorization="Bearer $TOKEN"}
Write-Host "username: $($profile.username), email: $($profile.email), rol_nombre: $($profile.rol_nombre)"

Write-Host "TEST 4: Perfil SIN token"
try {
    Invoke-RestMethod -Uri "http://localhost:8000/api/v1/auth/me"
} catch {
    Write-Host $_.Exception.Message
}

Write-Host "TEST 5: Login wrong password"
try {
    Invoke-RestMethod -Uri "http://localhost:8000/api/v1/auth/login" -Method Post -Body "username=admin&password=wrongpassword" -ContentType "application/x-www-form-urlencoded"
} catch {
    Write-Host $_.Exception.Message
}

Write-Host "TEST 6: Crear alerta CON token"
$alertaBody = @{nodo_id="BQ_20_DE_JULIO"; tipo="presion_baja"; severidad="warning"; descripcion="Test auth Fase 2C"} | ConvertTo-Json
$alerta = Invoke-RestMethod -Uri "http://localhost:8000/api/v1/alertas/" -Method Post -Body $alertaBody -ContentType "application/json" -Headers @{Authorization="Bearer $TOKEN"}
Write-Host "id: $($alerta.id), mensaje: $($alerta.mensaje), creado_por: $($alerta.creado_por)"

Write-Host "TEST 7: Crear alerta SIN token"
try {
    Invoke-RestMethod -Uri "http://localhost:8000/api/v1/alertas/" -Method Post -Body $alertaBody -ContentType "application/json"
} catch {
    Write-Host $_.Exception.Message
}

Write-Host "TEST 8: Swagger tags"
$docs = (Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:8000/docs").Content
if ($docs -match "Autenticaci.n") {
    Write-Host "✅ Tag Auth visible"
} else {
    Write-Host "❌ Tag Auth no encontrada"
}
