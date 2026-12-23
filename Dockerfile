# Start Creative — static site served by Nginx (for Coolify)
FROM nginx:1.30-alpine
RUN rm -rf /usr/share/nginx/html/*
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html 404.html robots.txt security.txt sitemap.xml /usr/share/nginx/html/
COPY img /usr/share/nginx/html/img
COPY assets /usr/share/nginx/html/assets
COPY projects /usr/share/nginx/html/projects
COPY blog /usr/share/nginx/html/blog
# a broken nginx.conf fails the build, so the running site stays up
RUN nginx -t
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1/healthz || exit 1
