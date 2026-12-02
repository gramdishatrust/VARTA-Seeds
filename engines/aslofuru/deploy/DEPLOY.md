# Putting the portal on the EC2 box

Written for the instance you pasted: Ubuntu, 4 vCPU, 15 GiB RAM, 36 GB free.
Run these from your laptop and from the box as marked. Nothing here needs me to
have access to the machine.

The shape of it: the portal keeps running on `127.0.0.1:8000` exactly as it does
on your laptop, systemd restarts it if it dies, and nginx is the only thing
facing the internet. The 1.8 GB of rasters go up with `rsync`, not through git.

---

## 0. Before you start

**Open the right ports in the EC2 security group.** Inbound 80 and 443 from
anywhere, and 22 from your own IP only. **Do not open 8000** — nothing outside
the box should reach the Python server directly.

**You need a domain name.** gramdisha.org is HTTPS, so a browser will refuse to
embed `http://<ec2-ip>` in an iframe, and Let's Encrypt will not issue a
certificate for a bare IP. Ask Gupta-jee for a subdomain, something like
`apple.gramdisha.org`, pointed at this box's Elastic IP with an A record.

**Give the box an Elastic IP** if it does not have one, or the address changes
on every stop/start and the DNS record goes stale.

---

## 1. On the box — user, packages, directories

```bash
sudo adduser --system --group --home /opt/varta varta
sudo mkdir -p /opt/varta/app /opt/varta/data
sudo apt update
sudo apt install -y python3-venv python3-dev nginx rsync
```

`rasterio` ships its own GDAL in the wheel, so there is no system GDAL to
install and no PPA to add.

---

## 2. On the box — the virtualenv

```bash
sudo python3 -m venv /opt/varta/venv
sudo /opt/varta/venv/bin/pip install --upgrade pip
```

Ubuntu 24.04 ships Python 3.12. The project was built and checked on 3.11, and
rasterio 1.4.4 and numpy 2.4.6 both publish 3.12 wheels, so this should be fine
— but it is a version you have not run the tests on. Run them once it is up
(step 7) before you believe any number it prints.

---

## 3. From your laptop — get the code onto the box

`deploy/varta-app.zip` holds everything the portal needs except the rasters:
the package, the catalogue JSONs, the two chill surfaces, the tests and these
deploy files.

```bash
scp engines/aslofuru/deploy/varta-app.zip ubuntu@<elastic-ip>:/tmp/
```

On the box:

```bash
sudo apt install -y unzip
sudo unzip -q /tmp/varta-app.zip -d /opt/varta/app
sudo /opt/varta/venv/bin/pip install -r /opt/varta/app/deploy/requirements.txt
ls /opt/varta/app
```

That last `ls` must show `varta`, `data`, `outputs` and `deploy` directly, not
nested inside another folder. The code resolves its data directories by
counting levels up from itself, so one extra folder breaks every lookup.

### If you would rather use git

Same result. The repo root is this `varta` directory:

```bash
cd engines/aslofuru
git init
printf '__pycache__/\n*.pyc\n.venv/\noutputs/*.tif\n!outputs/chill_historical_*.tif\n' > .gitignore
git add -A && git commit -m "VARTA apple portal"
git remote add origin git@github.com:<you>/appleproject.git
git push -u origin main
```

**Do not ignore `data/`.** An earlier draft of this file said to, and that was
wrong. The `data/` directory inside this repo is 804 KB and holds the
catalogue JSONs the portal reads on every request. The 1.8 GB of rasters sit
one level up, outside the repo, so they are never in scope for git and need no
rule at all. Ignoring `data/` would ship a site with no cultivars in it.

## 4. On the box — fetch the rasters

Do not upload 1.8 GB from your laptop. Every raster the portal reads is public
and needs no login, so the box downloads them itself, from the same places they
came from originally. EC2's network will do in minutes what your home
connection would take hours over.

```bash
sudo -u varta bash /opt/varta/app/deploy/fetch_data.sh /opt/varta/data
```

That pulls:

| layer | from | size |
|---|---|---|
| Copernicus DEM GLO-30, 13 tiles | AWS Open Data mirror | ~540 MB |
| ESA WorldCover 10 m, 4 tiles | `esa-worldcover.s3...` | ~480 MB |
| CHELSA V2.1, bio1 and bio12 | `os.zhdk.cloud.switch.ch` | ~770 MB |
| SoilGrids 250 m, 27 rasters | ISRIC WCS | ~42 MB |

It skips anything already downloaded and resumes part-files, so a dropped
connection costs nothing — just run it again. It prints the file counts at the
end; they should read **13 / 4 / 2 / 27**.

### 4b. The one file that cannot be downloaded

The gazetteer is built from GADM and GeoNames by
`scripts/17_build_gazetteer.py`, not fetched, so it ships in the zip:

```bash
sudo -u varta mkdir -p /opt/varta/data/boundaries
sudo cp /opt/varta/app/deploy/gazetteer.json /opt/varta/data/boundaries/
sudo cp /opt/varta/app/deploy/district_name_crosswalk.csv /opt/varta/data/boundaries/
sudo chown -R varta:varta /opt/varta/data
```

Without it the village picker is empty and a grower can only enter coordinates.

### Why this path and not another

`site.py` finds its rasters two directories above itself, and `app.py` finds the
gazetteer three above. With the code at `/opt/varta/app`, that puts the data at
`/opt/varta/data`. Step 7 is what tells you whether you got it right.

## 5. On the box — the service

```bash
sudo cp /opt/varta/app/deploy/varta.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now varta
sudo systemctl status varta
curl -s localhost:8000 | head -5
```

`GDAL_CACHEMAX=1024` is set in the unit. The box has 15 GB and the app uses 55
MB, so letting GDAL hold a gigabyte of raster blocks in memory is free speed on
repeat lookups in the same district.

---

## 6. On the box — nginx and TLS

Only once the DNS A record is live and resolving.

```bash
sudo cp /opt/varta/app/deploy/nginx-varta.conf /etc/nginx/sites-available/varta
sudo sed -i 's/REPLACE_WITH_YOUR_DOMAIN/apple.gramdisha.org/' /etc/nginx/sites-available/varta
sudo ln -sf /etc/nginx/sites-available/varta /etc/nginx/sites-enabled/varta
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

sudo snap install --classic certbot
sudo ln -sf /snap/bin/certbot /usr/bin/certbot
sudo certbot --nginx -d apple.gramdisha.org
```

certbot rewrites the file to add the certificate and the redirect from 80 to
443, and installs a renewal timer. The `frame-ancestors` header in the config
is what lets gramdisha.org embed the page and stops anyone else doing it.

---

## 7. Check it before telling anyone

Do not skip this. The box runs a different Python than your laptop.

```bash
cd /opt/varta/app && sudo -u varta /opt/varta/venv/bin/python -m pytest -q
```

Then score the two plots from the blog post and confirm the numbers match what
is published:

```bash
cd /opt/varta/app && sudo -u varta /opt/varta/venv/bin/python -c "
import sys; sys.path.insert(0,'.')
from varta import site
for la,lo in ((33.598,74.894),(34.671,74.675)):
    c=site.sample_site(la,lo)
    print(la, lo, 'elev', c.elevation_m, 'chill', c.chill_hours, 'pH', c.soil_ph)
"
```

Expect **144 passed, 16 skipped**.

Four of those tests only pass when the raster stack is readable:

```
test_a_hard_limit_is_not_averaged_into_the_weighted_score
test_the_verdict_separates_a_bad_plot_from_a_bad_plant
test_least_suitable_land_is_not_reported_as_fine
test_a_site_verdict_names_the_factor_that_is_dragging_it
```

They fail with an `IndexError` when the rasters are missing or in the wrong
place, which makes them the check that step 4 worked. If those four fail and
the rest pass, the code is fine and the data path is wrong — the rasters must
be at `/opt/varta/data`, one level above `/opt/varta/app`. The same goes for
elevation coming back `None` above.

---

## 8. Embedding it in the blog

Once HTTPS is live, add an iframe block to the post:

```html
<iframe src="https://apple.gramdisha.org/" width="100%" height="900"
        style="border:1px solid #d7dde2;border-radius:8px"
        title="VARTA apple site check" loading="lazy"></iframe>
```

Check it in the WordPress preview before publishing. If the frame is blank,
open the browser console: a mixed-content or `frame-ancestors` error tells you
which of step 6's two pieces is wrong.

---

## Things worth knowing

**The web server is `ThreadingHTTPServer`.** That is Python's standard library
server, not a production one. Behind nginx it is acceptable here — nginx
terminates TLS, buffers responses and absorbs slow clients, which is most of
what the standard library server handles badly — and this will serve a handful
of people at 74 ms a request. If it ever faces real traffic, the portal needs a
WSGI adapter and gunicorn, which is a real change to `app.py` rather than a
config tweak.

**The data is read-only and the service is sandboxed.** `ProtectSystem=strict`
and `ReadOnlyPaths=/opt/varta` mean a bug in the request handler cannot write
anywhere on the box. The portal never writes, so nothing is lost by this.

**Updating the code** is `git pull` in `/opt/varta/app` then
`sudo systemctl restart varta`. Updating the data is another `rsync`; nothing
else changes.

**Costs.** A 4 vCPU / 16 GB instance is around $120-150 a month on demand. This
workload fits a `t3.micro` or `t4g.small` at roughly $7-12. If you are paying
for this box yourself, move it before you leave it running.
