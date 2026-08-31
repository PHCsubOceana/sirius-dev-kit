<#
  suivi_cible.ps1 - bascule le suivi natif du robot Sirius entre MAIN et VISAGE
  via une commande ROS envoyee en SSH (le mode tient, un seul envoi suffit).
  Prerequis : cle SSH sans mot de passe sur le robot (voir README_suivi_cible.md).
  Usage :
    .\suivi_cible.ps1 hand
    .\suivi_cible.ps1 face
    .\suivi_cible.ps1 hand -ip 192.168.1.42
#>
param(
  [Parameter(Mandatory=$true)][ValidateSet('hand','face')][string]$mode,
  [string]$ip  = '192.168.1.42',
  [string]$key = "$env:USERPROFILE\.ssh\sirius_key"
)
$rosenv = 'export ROS_DOMAIN_ID=33 ROS_LOCALHOST_ONLY=1 CYCLONEDDS_URI=file:///root/cyclonedds.xml RMW_IMPLEMENTATION=rmw_cyclonedds_cpp; source /opt/ros/humble/setup.bash; source /root/sirius_ros2/install/setup.bash'
$cmd = "$rosenv; ros2 topic pub --once /face_tracker/control std_msgs/msg/String '{data: follow_$mode}'"
Write-Host "-> bascule suivi '$mode' vers robot $ip ..."
ssh -i "$key" "root@$ip" "$cmd"
if ($LASTEXITCODE -eq 0) { Write-Host "OK: le robot suit maintenant: $mode" -ForegroundColor Green }
else { Write-Host "Echec SSH (code $LASTEXITCODE). Cle en place ? Robot joignable ?" -ForegroundColor Red }
