# suivi_cible.ps1 — suivi MAIN / VISAGE natif du robot Sirius

Bascule le suivi natif du robot entre la **main** et le **visage**, via une
commande ROS interne (`/face_tracker/control`) envoyee en SSH. Le suivi est
100 % natif (fluide, a bord, sans latence) — ce script ne fait que le declencher.

## Installation de la cle SSH (une fois)
Dans PowerShell, sur le PC :
```powershell
# 1. generer une cle dediee
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\sirius_key" -N '""'
# 2. la deposer sur le robot (mot de passe root une derniere fois)
type "$env:USERPROFILE\.ssh\sirius_key.pub" | ssh root@<IP_ROBOT> "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
# 3. verifier (doit repondre sans mot de passe)
ssh -i "$env:USERPROFILE\.ssh\sirius_key" root@<IP_ROBOT> "echo OK"
```

## Usage
```powershell
.\suivi_cible.ps1 hand     # le robot suit la main
.\suivi_cible.ps1 face     # retour au suivi du visage
.\suivi_cible.ps1 hand -ip 192.168.1.42    # IP robot differente
```

## Directement en SSH sur le robot (sans ce script)
```bash
export ROS_DOMAIN_ID=33 ROS_LOCALHOST_ONLY=1 CYCLONEDDS_URI=file:///root/cyclonedds.xml RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
source /opt/ros/humble/setup.bash; source /root/sirius_ros2/install/setup.bash
ros2 topic pub --once /face_tracker/control std_msgs/msg/String '{data: follow_hand}'
```
