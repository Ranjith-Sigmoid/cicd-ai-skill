#!/bin/bash
sudo apt-get install -y libreoffice fonts-dejavu
sudo cp report.service /etc/systemd/system/
sudo systemctl enable report
