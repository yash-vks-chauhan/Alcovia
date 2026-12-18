# Alcovia website

![The parent view: one sentence about today, with each goal as a trail up a mountain](../docs/website.jpg)

The page at `/` introduces the programme, then opens the app as any of the 33 identities. Start with [a parent](http://127.0.0.1:8000/#P004), [a teen](http://127.0.0.1:8000/#ST006) or [a coach](http://127.0.0.1:8000/#C01), and use the name at the top right to switch. It opens on a short title sequence: the mark is drawn as a route while a count follows the real loading, the range is surveyed as a contour map, and the map becomes the mountain. The page is a climb told by scrolling: each chapter holds still while its words come into focus and the camera moves on. Each view of the app opens with one sentence about what matters today, and every underlined word leads to the action behind it.

- **Same rules.** This folder is plain HTML, CSS and JavaScript modules with no build step. It calls the eight tools, so every rule in the [main README](../README.md) applies to it.
- **Two extra reads.** `alcovia/website.py` lists the demo identities and the starts `reschedule_session` would accept. The picker never offers a time the service would refuse. Neither read is part of the tool schema.
- **Retries.** After a lost or unreadable reply, trying again reuses the same `Idempotency-Key`.
- **Own files only.** A content security policy refuses inline code and other origins. Text from the service is never treated as markup.
- **Reach.** Keyboard, touch, screen readers and reduced motion are supported. With reduced motion the title sequence is skipped. Without WebGL 2, a still picture replaces the live mountain.
- **Credits.** The scroll effects and several controls adapt [Vue Bits](https://vue-bits.dev): Scroll Float, Scroll Reveal, Scroll Velocity, Option Wheel and others. See the [notices](THIRD-PARTY.txt) and [how the landscapes are made](landscapes/README.md).

Run the service as the main README says, then open http://127.0.0.1:8000. Its checks: `uv run --locked pytest -v tests/test_website.py` for routes, offered times, wording and retries, and `node --test tests/website.test.mjs` for the sentences the app writes.
