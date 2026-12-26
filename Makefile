.PHONY: build serve deploy new days day

build:
	python build.py

serve: build
	python -m http.server -d public 8000

deploy: days build
	aws s3 sync public/ s3://darkdell.www --delete
	aws cloudfront create-invalidation --distribution-id ERL3QRNQL3Q5K --paths "/*"

new:
	@read -p "Post slug: " slug; \
	dir="content/posts/$$(date +%Y)/$$(date +%m)"; \
	mkdir -p "$$dir"; \
	file="$$dir/$$(date +%d)-$$slug.md"; \
	echo "# $$slug" > "$$file"; \
	$${EDITOR:-vim} "$$file"

# Refresh the days record from bottomuplabs.ai's public files. A failed fetch
# leaves the committed record in place.
days:
	-python days.py

# Open (and create, if need be) the plain file for one day's own words.
day:
	@printf "Day (YYYY-MM-DD, blank for today): "; read day; \
	day=$$(date -d "$${day:-today}" +%F) || exit 1; \
	file="content/days/$$(echo $$day | tr - /).md"; \
	mkdir -p "$$(dirname "$$file")"; \
	touch "$$file"; \
	$${EDITOR:-vim} "$$file"
