// PM2 Ecosystem Configuration for DigiHub WA
// Menjalankan wa_engine (Node.js Baileys) & Broadcast Worker secara otomatis.
// Jalankan di server: pm2 start deploy/ecosystem.config.js && pm2 save

module.exports = {
  apps: [
    {
      name: "digihub-wa-engine",
      cwd: "/var/www/digihub-wa/wa_engine",
      script: "index.js",
      instances: 1,
      autorestart: true,
      watch: false,
      max_memory_restart: "512M",
      env: {
        NODE_ENV: "production",
        HOST: "127.0.0.1",
        PORT: 3001,
      },
    },
    {
      name: "digihub-broadcast-worker",
      cwd: "/var/www/digihub-wa",
      script: "/var/www/digihub-wa/venv/bin/python",
      args: "manage.py run_broadcast_worker --interval 5",
      interpreter: "none",
      instances: 1,
      autorestart: true,
      watch: false,
      max_memory_restart: "300M",
    },
  ],
};
