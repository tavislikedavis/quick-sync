# title: Quick Sync?
# desc: A boss-fight shmup. Ship your code while your manager tries to "quickly sync".
# controls: arrows/WASD move, Z/Space (hold) fire, X do-not-disturb, Enter start, Q quit

import math
import os
import sys

import pyxel

W, H = 200, 200

SCENE_TITLE, SCENE_PLAY, SCENE_WIN, SCENE_LOSE, SCENE_L2_INTRO = range(5)

LEVEL_NAMES = ["Open Floor", "The Kitchen"]

PLAYER_SPEED = 2
PLAYER_FOCUS = 7
PLAYER_DND = 4
FIRE_INTERVAL = 4
SHOT_SPEED = 5
INVULN_FRAMES = 100

BOSS_HP = 280
PM_HP = 160
BOSS_Y = 30

PING_TEXTS = ["hey", "ping", "?", "u there?", "+1", "hi!!", "yo"]
SYNC_TEXTS = [
    "quick sync?",
    "quick huddle",
    "got a sec?",
    "hop on a call?",
    "circling back",
    "any updates?",
    "5 min?",
    "jump on zoom?",
]
INVITE_TEXTS = ["Quick Chat", "Sync", "Touch Base", "Alignment", "1:1", "Standup 2", "Pre-mtg"]
BIG_CHAT_SHORT = "Can we chat?"
BIG_CHAT_FULL = "Can we chat? it won't take long"
RAGE_TEXTS = ["per my last message", "just bumping this", "URGENT", "??", "following up"]
PM_STATUS_TEXTS = [
    "where are we?",
    "ETA?",
    "blockers?",
    "status update",
    "what's the timeline",
    "is it deployed?",
    "can you hop on?",
]
PM_PROTECT_LINES = ["I've got this", "let me handle it"]
MGR_YELL_AT_PM = [
    "who asked you?",
    "pm, sit down",
    "not now karen",
    "back to jira",
    "i see no update",
]
PHASE_LINES = [
    "hey! got a sec?",
    "I'll just throw something on your cal",
    "Can we chat? it won't take long",
    "per my last message...",
]
HIT_QUIPS = ["ok sure", "uh, yeah?", "joining...", "sure, 5 min", "brb", "on mute"]
WIN_LINE = "ok let's take this offline"
LOSE_LINE = "It did, in fact, take long."

# Image bank 0 layout
SPR_MANAGER = (0, 0)
SPR_DEV = (16, 0)
SPR_COFFEE = (32, 0)
SPR_PM = (48, 0)
SPR_COFFEE_MACHINE = (64, 0)

bullets = []  # interruptions (enemy projectiles)
shots = []  # player projectiles
effects = []  # floating text, sparks, rings
pickups = []


def overlaps(a, b):
    return a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h


def cleanup(entities):
    entities[:] = [e for e in entities if e.is_alive]


def text_w(s):
    return len(s) * 4


def center_text(y, s, col):
    pyxel.text((W - text_w(s)) // 2, y, s, col)


def shadow_text(x, y, s, col, shadow=1):
    pyxel.text(x + 1, y + 1, s, shadow)
    pyxel.text(x, y, s, col)


def big_text(cx, y, s, col, scale):
    """Draw scaled text by rendering into image bank 1 and blitting it."""
    img = pyxel.images[1]
    w = text_w(s)
    img.rect(0, 0, w, 6, 0)
    img.text(0, 0, s, col)
    # blt scales around the region's center, so position by center
    pyxel.blt(cx - w / 2, y, 1, 0, 0, w, 6, 0, scale=scale)


class Box:
    """Simple AABB holder for collision tests."""

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h


# ---------------------------------------------------------------------------
# Interruptions
# ---------------------------------------------------------------------------


class Badge:
    """A red notification dot. Small, fast, comes in spreads."""

    def __init__(self, x, y, angle, speed):
        self.x, self.y = x, y
        self.vx = math.cos(math.radians(angle)) * speed
        self.vy = math.sin(math.radians(angle)) * speed
        self.w = self.h = 5
        self.is_alive = True
        bullets.append(self)

    def hitbox(self):
        return Box(self.x - 1.5, self.y - 1.5, 3, 3)

    def update(self):
        self.x += self.vx
        self.y += self.vy
        if not (-10 < self.x < W + 10 and -10 < self.y < H + 10):
            self.is_alive = False
            App.stats["dodged"] += 1

    def draw(self):
        pyxel.circ(self.x, self.y, 2.5, 8)
        pyxel.pset(self.x, self.y - 1, 7)
        pyxel.pset(self.x, self.y + 1, 7)


class Bubble:
    """A chat message. Text is the projectile."""

    STYLES = {
        "chat": (7, 1, 13),  # bg, fg, border
        "ping": (6, 1, 12),
        "invite": (12, 7, 1),
        "big": (10, 1, 9),
        "rage": (8, 7, 2),
    }

    def __init__(
        self,
        x,
        y,
        text,
        vx=0.0,
        vy=1.0,
        style="chat",
        homing=0.0,
        wobble=0.0,
        life=None,
        grow_to=None,
    ):
        self.x, self.y = x, y  # center
        self.text = text
        self.vx, self.vy = vx, vy
        self.style = style
        self.homing = homing
        self.wobble = wobble
        self.life = life
        self.grow_to = grow_to
        self.age = 0
        self.is_alive = True
        self.resize()
        bullets.append(self)

    def resize(self):
        self.w = text_w(self.text) + 5
        self.h = 9

    def hitbox(self):
        # Slightly forgiving: shrink by 2px on each side
        return Box(self.x - self.w / 2 + 2, self.y - self.h / 2 + 2, self.w - 4, self.h - 4)

    def update(self):
        self.age += 1

        if self.grow_to and self.age == 45:
            self.text = self.grow_to
            self.grow_to = None
            self.resize()

        if self.homing:
            target = App.instance.player
            dx = target.x - self.x
            dy = target.y - self.y
            d = math.hypot(dx, dy) or 1
            speed = math.hypot(self.vx, self.vy) or 0.6
            self.vx += (dx / d * speed - self.vx) * self.homing
            self.vy += (dy / d * speed - self.vy) * self.homing

        self.x += self.vx + (math.sin(self.age * 0.12) * self.wobble)
        self.y += self.vy
        if self.homing:
            # Homing bubbles stay fully on screen so they're always readable
            self.x = pyxel.clamp(self.x, self.w / 2 + 1, W - self.w / 2 - 1)

        if self.life is not None:
            self.life -= 1
            if self.life <= 0:
                self.is_alive = False
                FloatText(self.x, self.y, "(45 min later)", 13)
                return

        margin = self.w
        if not (-margin < self.x < W + margin and -20 < self.y < H + 20):
            self.is_alive = False
            App.stats["dodged"] += 1

    def draw(self):
        bg, fg, border = self.STYLES[self.style]
        x = self.x - self.w / 2
        y = self.y - self.h / 2
        if self.style == "invite":
            # Calendar event block: colored bar on the left
            pyxel.rect(x, y, self.w, self.h, bg)
            pyxel.rect(x, y, 2, self.h, border)
            pyxel.text(x + 3, y + 2, self.text, fg)
            return
        pyxel.rect(x + 1, y, self.w - 2, self.h, bg)
        pyxel.rect(x, y + 1, self.w, self.h - 2, bg)
        pyxel.rectb(x + 1, y, self.w - 2, 1, border)
        pyxel.rectb(x + 1, y + self.h - 1, self.w - 2, 1, border)
        pyxel.line(x, y + 1, x, y + self.h - 2, border)
        pyxel.line(x + self.w - 1, y + 1, x + self.w - 1, y + self.h - 2, border)
        # Speech tail
        pyxel.tri(x + 3, y + self.h - 1, x + 7, y + self.h - 1, x + 3, y + self.h + 2, bg)
        pyxel.text(x + 3, y + 2, self.text, fg)


# ---------------------------------------------------------------------------
# Effects & pickups
# ---------------------------------------------------------------------------


class FloatText:
    def __init__(self, x, y, text, col, life=40):
        self.x, self.y = x - text_w(text) / 2, y
        self.text, self.col, self.life = text, col, life
        self.is_alive = True
        effects.append(self)

    def update(self):
        self.y -= 0.5
        self.life -= 1
        self.is_alive = self.life > 0

    def draw(self):
        shadow_text(self.x, self.y, self.text, self.col)


class Spark:
    def __init__(self, x, y, col=10):
        self.x, self.y, self.col = x, y, col
        self.r = 1
        self.is_alive = True
        effects.append(self)

    def update(self):
        self.r += 1
        self.is_alive = self.r < 5

    def draw(self):
        pyxel.circb(self.x, self.y, self.r, self.col)


class Ring:
    """Do-not-disturb shockwave."""

    def __init__(self, x, y):
        self.x, self.y = x, y
        self.r = 4
        self.is_alive = True
        effects.append(self)

    def update(self):
        self.r += 7
        self.is_alive = self.r < 300

    def draw(self):
        pyxel.circb(self.x, self.y, self.r, 11)
        pyxel.circb(self.x, self.y, self.r - 3, 3)


class Coffee:
    def __init__(self, x):
        self.x, self.y = x, -8
        self.w = self.h = 8
        self.is_alive = True
        pickups.append(self)

    def update(self):
        self.y += 0.8
        self.x += math.sin(pyxel.frame_count * 0.08) * 0.4
        if self.y > H:
            self.is_alive = False

    def draw(self):
        pyxel.blt(self.x, self.y, 0, *SPR_COFFEE, 8, 8, 0)


# ---------------------------------------------------------------------------
# Player & Boss
# ---------------------------------------------------------------------------


class Player:
    def __init__(self):
        self.x, self.y = W / 2, H - 30  # center
        self.focus = PLAYER_FOCUS
        self.dnd = PLAYER_DND
        self.invuln = 0
        self.fire_cd = 0
        self.status_timer = 0

    def hitbox(self):
        # Tiny bullet-hell hitbox around the dev's head
        return Box(self.x - 2, self.y - 2, 4, 4)

    def body(self):
        return Box(self.x - 7, self.y - 7, 14, 14)

    def update(self):
        dx = (btn_any(pyxel.KEY_RIGHT, pyxel.KEY_D, pyxel.GAMEPAD1_BUTTON_DPAD_RIGHT)) - (
            btn_any(pyxel.KEY_LEFT, pyxel.KEY_A, pyxel.GAMEPAD1_BUTTON_DPAD_LEFT)
        )
        dy = (btn_any(pyxel.KEY_DOWN, pyxel.KEY_S, pyxel.GAMEPAD1_BUTTON_DPAD_DOWN)) - (
            btn_any(pyxel.KEY_UP, pyxel.KEY_W, pyxel.GAMEPAD1_BUTTON_DPAD_UP)
        )
        speed = PLAYER_SPEED * (0.7071 if dx and dy else 1)
        # Hold shift to move precisely
        if pyxel.btn(pyxel.KEY_SHIFT) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_B):
            speed *= 0.5
        self.x = pyxel.clamp(self.x + dx * speed, 8, W - 8)
        self.y = pyxel.clamp(self.y + dy * speed, 60, H - 18)

        self.fire_cd -= 1
        if btn_any(pyxel.KEY_Z, pyxel.KEY_SPACE, pyxel.GAMEPAD1_BUTTON_A) and self.fire_cd <= 0:
            self.fire_cd = FIRE_INTERVAL
            Shot(self.x - 4, self.y - 8)
            Shot(self.x + 2, self.y - 8)
            sfx(3, 0)

        if btnp_any(pyxel.KEY_X, pyxel.GAMEPAD1_BUTTON_X) and self.dnd > 0:
            self.dnd -= 1
            self.do_not_disturb()

        if self.invuln > 0:
            self.invuln -= 1
        if self.status_timer > 0:
            self.status_timer -= 1

    def do_not_disturb(self):
        Ring(self.x, self.y)
        declined = 0
        for b in bullets:
            if declined < 6 and isinstance(b, Bubble):
                FloatText(b.x, b.y, "declined", 11, 30)
                declined += 1
            b.is_alive = False
        App.stats["declined"] += len(bullets)
        self.invuln = max(self.invuln, 45)
        App.instance.boss.stun = 75
        App.instance.banner("DO NOT DISTURB", 11, 50)
        sfx(3, 4)

    def hit(self):
        if self.invuln > 0:
            return
        self.focus -= 1
        self.invuln = INVULN_FRAMES
        self.status_timer = INVULN_FRAMES
        App.stats["meetings"] += 1
        FloatText(self.x, self.y - 12, HIT_QUIPS[pyxel.rndi(0, len(HIT_QUIPS) - 1)], 10)
        # Clear nearby interruptions so a hit doesn't chain
        for b in bullets:
            if math.hypot(b.x - self.x, b.y - self.y) < 40:
                b.is_alive = False
        App.instance.shake = 8
        sfx(3, 2)

    def draw(self):
        if self.invuln > 0 and pyxel.frame_count % 4 < 2:
            return
        pyxel.blt(self.x - 8, self.y - 8, 0, *SPR_DEV, 16, 16, 0)
        # Focus mode glow on the headphones when DND is available
        if pyxel.btn(pyxel.KEY_SHIFT):
            pyxel.circb(self.x, self.y, 2, 7)


class Shot:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.w, self.h = 2, 6
        self.is_alive = True
        shots.append(self)

    def update(self):
        self.y -= SHOT_SPEED
        if self.y < -8:
            self.is_alive = False

    def draw(self):
        pyxel.rect(self.x, self.y, self.w, self.h, 11)
        pyxel.pset(self.x, self.y, 7)


class Boss:
    def __init__(self):
        self.x, self.y = W / 2, BOSS_Y  # center
        self.hp = BOSS_HP
        self.t = 0
        self.flash = 0
        self.stun = 0
        self.phase = 0
        self.big_chat = None

    def box(self):
        return Box(self.x - 9, self.y - 9, 18, 18)

    def phase_for_hp(self):
        r = self.hp / BOSS_HP
        if r > 0.75:
            return 1
        if r > 0.5:
            return 2
        if r > 0.25:
            return 3
        return 4

    def aim(self, tx, ty):
        return math.degrees(math.atan2(ty - self.y, tx - self.x))

    def update(self, player):
        self.t += 1
        if self.flash > 0:
            self.flash -= 1

        p = self.phase_for_hp()
        if p != self.phase:
            self.phase = p
            App.instance.toast(PHASE_LINES[p - 1])
            if p > 1:
                sfx(3, 1)


        speed = 1.0 + (p - 1) * 0.25
        self.x = W / 2 + math.sin(self.t * 0.02 * speed) * 62
        self.y = BOSS_Y + math.sin(self.t * 0.05) * 5

        if self.stun > 0:
            self.stun -= 1
            return
        if self.t < 60:
            return  # grace period

        f = self.t
        aim = self.aim(player.x, player.y)

        # Phase 1+: notification badge spreads
        badge_every = [0, 100, 90, 78, 68][p]
        if f % badge_every == 0:
            n = 1 + p
            spread = 14 + p * 4
            for i in range(n):
                a = aim - spread + (2 * spread) * i / (n - 1)
                Badge(self.x, self.y + 8, a, 1.4 + p * 0.12)

        # Phase 1+: chat bubbles
        chat_every = [0, 170, 150, 130, 110][p]
        if f % chat_every == 0:
            text = SYNC_TEXTS[pyxel.rndi(0, len(SYNC_TEXTS) - 1)]
            a = math.radians(aim + pyxel.rndf(-15, 15))
            spd = 0.8 + p * 0.08
            Bubble(self.x, self.y + 12, text, math.cos(a) * spd, math.sin(a) * spd, wobble=0.4)

        # Phase 1+: short text pings rained from random spots
        if f % [0, 120, 110, 100, 85][p] == 25:
            text = PING_TEXTS[pyxel.rndi(0, len(PING_TEXTS) - 1)]
            Bubble(pyxel.rndf(20, W - 20), -6, text, 0, 1.1 + p * 0.1, style="ping")

        # Phase 2+: calendar invite walls with a gap
        if p >= 2 and f % [0, 0, 380, 340, 300][p] == 100:
            self.invite_wall()

        # Phase 3+: the big one, which homes in slowly and expands
        if p >= 3 and (self.big_chat is None or not self.big_chat.is_alive) and f % 300 == 0:
            self.big_chat = Bubble(
                self.x,
                self.y + 14,
                BIG_CHAT_SHORT,
                0,
                0.6,
                style="big",
                homing=0.03,
                life=330,
                grow_to=BIG_CHAT_FULL,
            )
            sfx(3, 1)

        # Phase 4: rage follow-ups, fast and aimed
        if p >= 4 and f % 100 == 0:
            text = RAGE_TEXTS[pyxel.rndi(0, len(RAGE_TEXTS) - 1)]
            a = math.radians(aim)
            Bubble(self.x, self.y + 12, text, math.cos(a) * 2.1, math.sin(a) * 2.1, style="rage")

    def invite_wall(self):
        seg_w = 48
        gap_w = 52
        gap_x = pyxel.rndi(10, W - gap_w - 10)
        x = -4
        while x < W:
            if x + seg_w > gap_x and x < gap_x + gap_w:
                x = gap_x + gap_w
                continue
            label = INVITE_TEXTS[pyxel.rndi(0, len(INVITE_TEXTS) - 1)]
            label = label[: (seg_w - 6) // 4]
            b = Bubble(x + seg_w / 2, -8, label, 0, 0.9, style="invite")
            b.w = seg_w - 2
            x += seg_w

    def hit(self):
        self.hp -= 2
        self.flash = 3
        App.stats["loc"] += 10
        if pyxel.frame_count % 3 == 0:
            sfx(2, 3)

    def draw(self):
        if self.flash > 0:
            for c in range(16):
                pyxel.pal(c, 7)
        pyxel.blt(self.x - 12, self.y - 12, 0, *SPR_MANAGER, 16, 16, 0, scale=1.5)
        pyxel.pal()
        if self.stun > 0 and pyxel.frame_count % 20 < 14:
            shadow_text(self.x - 14, self.y - 22, "...hello?", 13)




class ProductManager:
    """Wave 2 boss. Blocks shots for the manager, yells status updates."""

    def __init__(self):
        self.x, self.y = W - 40, BOSS_Y + 10
        self.hp = PM_HP
        self.max_hp = PM_HP
        self.t = 0
        self.flash = 0
        self.active = False
        self.protecting = False

    def box(self):
        return Box(self.x - 9, self.y - 9, 18, 18)

    def aim(self, tx, ty):
        return math.degrees(math.atan2(ty - self.y, tx - self.x))

    def activate(self):
        self.active = True
        App.instance.banner("PRODUCT MANAGER JOINED", 9, 60)
        App.instance.toast("let me add some context...")
        sfx(3, 1)

    def update(self, player, boss):
        if not self.active:
            return
        self.t += 1
        if self.flash > 0:
            self.flash -= 1

        mgr = boss
        dist_to_mgr = abs(self.x - mgr.x)
        if dist_to_mgr < 50 and pyxel.frame_count % 90 == 0:
            self.protecting = True
        elif self.protecting and dist_to_mgr > 80:
            self.protecting = False

        if self.protecting:
            target_x = mgr.x + (30 if self.x > mgr.x else -30)
            target_y = BOSS_Y + 8
            self.x += (target_x - self.x) * 0.04
            self.y += (target_y - self.y) * 0.04
        else:
            base_x = W / 2 + (60 if mgr.x < W / 2 else -60)
            self.x = pyxel.clamp(
                base_x + math.sin(self.t * 0.03) * 35, 14, W - 14
            )
            self.y = BOSS_Y + 10 + math.sin(self.t * 0.06) * 6

        if self.t < 30:
            return

        f = self.t
        aim_angle = self.aim(player.x, player.y)

        # Status update bubbles
        if f % 85 == 0:
            text = PM_STATUS_TEXTS[pyxel.rndi(0, len(PM_STATUS_TEXTS) - 1)]
            a = math.radians(aim_angle + pyxel.rndf(-20, 20))
            spd = 0.9
            Bubble(self.x, self.y + 12, text, math.cos(a) * spd, math.sin(a) * spd, style="ping")

        # Timeline badge spreads
        if f % 140 == 70:
            for i in range(3):
                a = aim_angle - 12 + i * 12
                Badge(self.x, self.y + 8, a, 1.2)

    def hit(self):
        self.hp -= 2
        self.flash = 3
        App.stats["loc"] += 10
        if pyxel.rndi(0, 5) == 0:
            line = MGR_YELL_AT_PM[pyxel.rndi(0, len(MGR_YELL_AT_PM) - 1)]
            App.instance.toast(line)

    def draw(self):
        if not self.active or self.hp <= 0:
            return
        if self.flash > 0:
            for c in range(16):
                pyxel.pal(c, 7)
        pyxel.blt(self.x - 12, self.y - 12, 0, *SPR_PM, 16, 16, 0, scale=1.5)
        pyxel.pal()


def btn_any(*keys):
    return any(pyxel.btn(k) for k in keys)


def btnp_any(*keys):
    return any(pyxel.btnp(k) for k in keys)


def sfx(ch, snd):
    if App.instance and App.instance.audio_ok:
        pyxel.play(ch, snd)


class App:
    instance = None
    stats = {}
    level = 1

    def __init__(self):
        App.instance = self
        # Suppress Pyxel's C-level audio warning on stdout (fd 1)
        _real_fd1 = os.dup(1)
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 1)
        pyxel.init(W, H, title="Quick Sync?", fps=60)
        os.dup2(_real_fd1, 1)
        os.close(devnull)
        os.close(_real_fd1)
        self.init_image()
        self.audio_ok = True
        try:
            self.init_sound()
        except Exception:
            self.audio_ok = False
        self.scene = SCENE_TITLE
        self.reset()
        self.play_music(0)
        pyxel.run(self.update, self.draw)

    def reset(self, level=1):
        App.level = level
        bullets.clear()
        shots.clear()
        effects.clear()
        pickups.clear()
        App.stats = {"loc": 0, "meetings": 0, "dodged": 0, "declined": 0, "frames": 0}
        self.player = Player()
        self.boss = Boss()
        self.pm = ProductManager()
        if level >= 2:
            self.pm.activate()
        self.shake = 0
        self.toast_text = ""
        self.toast_timer = 0
        self.banner_text = ""
        self.banner_col = 7
        self.banner_timer = 0
        self._pm_died = False
        self.end_timer = 0

    def init_image(self):
        img = pyxel.images[0]
        # Manager: glasses, blue shirt, red tie, badge on a lanyard
        img.set(
            *SPR_MANAGER,
            [
                "0000004444000000",
                "0000444444440000",
                "000444ffff444000",
                "0004ffffffff4000",
                "000ff11ff11ff000",
                "000ffffffffff000",
                "000ffff88ffff000",
                "0000ffffffff0000",
                "00000ffffff00000",
                "000ccc7887ccc000",
                "00ccccc88ccccc00",
                "0fccccc88cccccf0",
                "0fccccc88ccccdf0",
                "0fccccc77ccccdf0",
                "0005555555555000",
                "0005550000555000",
            ],
        )
        # Developer from behind: laptop, headphones, hoodie
        img.set(
            *SPR_DEV,
            [
                "0000000000000000",
                "000dddddddddd000",
                "000d66666666d000",
                "000d63b36b36d000",
                "000d66666666d000",
                "000dddddddddd000",
                "0000008888000000",
                "0000081111800000",
                "0000881111880000",
                "0000081111800000",
                "0002222222222000",
                "0022222222222200",
                "0f222222222222f0",
                "0022222222222200",
                "0002222222222000",
                "0000000000000000",
            ],
        )
        img.set(
            *SPR_COFFEE,
            [
                "00707000",
                "00070700",
                "77777700",
                "74444770",
                "74444707",
                "74444770",
                "77777700",
                "00000000",
            ],
        )
        # Product Manager: blazer, green scarf, clipboard on right side
        img.set(
            *SPR_PM,
            [
                "0000004444000000",
                "0000444444440000",
                "000444ffff444000",
                "0004ffffffff4000",
                "000ff11ff11ff000",
                "000ffffffffff0f0",
                "000ffff88ffff0fd",
                "0000ffffffff00fd",
                "00000ffffff000fd",
                "00099928829990fd",
                "00999998899999fd",
                "0f999998899999fd",
                "0f99999889999dfd",
                "0f99999229999df0",
                "0005555555555000",
                "0005550000555000"
            ],
        )

    def init_sound(self):
        s = pyxel.sounds
        s[0].set("c4a3", "p", "2", "f", 2)  # shot
        s[1].set("e3c3r e3c3", "t", "6", "n", 6)  # chat knock
        s[2].set("c2g1c1", "n", "765", "f", 8)  # pulled into meeting
        s[3].set("c4", "n", "2", "f", 2)  # boss hit tick
        s[4].set("c1c2c3c4e4g4c4", "s", "7776554", "n", 4)  # do not disturb
        s[5].set("c3e3g3c4", "p", "6", "n", 4)  # coffee
        s[6].set("c3e3g3c4r g3c4", "s", "6", "n", 12)  # shipped
        s[7].set("g2f2e2d2c2", "t", "6", "f", 16)  # game over
        self.bgm = {
            0: pyxel.gen_bgm(1, 0, 0, 7),  # title
            1: pyxel.gen_bgm(6, 0, 0, 3),  # battle
        }

    def play_music(self, key):
        if not self.audio_ok:
            return
        for ch, mml in enumerate(self.bgm[key][:3]):
            pyxel.play(ch, mml, loop=True)

    def toast(self, text):
        self.toast_text = text
        self.toast_timer = 150

    def banner(self, text, col, frames):
        self.banner_text = text
        self.banner_col = col
        self.banner_timer = frames

    # --- update ------------------------------------------------------------

    def update(self):
        if pyxel.btnp(pyxel.KEY_Q):
            pyxel.quit()

        if self.scene == SCENE_TITLE:
            if btnp_any(pyxel.KEY_RETURN, pyxel.GAMEPAD1_BUTTON_START):
                self.reset(level=1)
                self.scene = SCENE_PLAY
                self.play_music(1)
        elif self.scene == SCENE_L2_INTRO:
            self.end_timer += 1
            if self.end_timer > 90 and btnp_any(pyxel.KEY_RETURN, pyxel.GAMEPAD1_BUTTON_START):
                self.reset(level=2)
                self.scene = SCENE_PLAY
                self.play_music(1)
        elif self.scene == SCENE_PLAY:
            self.update_play()
        else:
            self.end_timer += 1
            for group in (bullets, effects):
                for e in group:
                    e.update()
                cleanup(group)
            if self.end_timer > 60 and btnp_any(pyxel.KEY_RETURN, pyxel.GAMEPAD1_BUTTON_START):
                # Level 1 win -> go to level 2 intro; otherwise back to title
                if self.scene == SCENE_WIN and App.level == 1:
                    self.scene = SCENE_L2_INTRO
                    self.end_timer = 0
                    pyxel.stop()
                else:
                    self.scene = SCENE_TITLE
                    self.play_music(0)

    def update_play(self):
        App.stats["frames"] += 1
        player, boss = self.player, self.boss
        player.update()
        boss.update(player)
        self.pm.update(player, boss)

        for group in (bullets, shots, effects, pickups):
            for e in group:
                e.update()

        # Coffee break every ~12 seconds
        if pyxel.frame_count % 600 == 300:
            Coffee(pyxel.rndi(20, W - 28))

        # Shots vs PM (blocks for manager when protecting) then boss
        bbox = boss.box()
        pm_bbox = self.pm.box() if self.pm.active else None
        for s in shots:
            hit_boss = overlaps(s, bbox)
            hit_pm = pm_bbox and overlaps(s, pm_bbox)
            if hit_boss or hit_pm:
                s.is_alive = False
                Spark(s.x, s.y)
                # PM absorbs shot when protecting
                if hit_pm and self.pm.protecting and not hit_boss:
                    self.pm.hit()
                elif hit_boss:
                    boss.hit()

        # Interruptions vs player
        hb = player.hitbox()
        for b in bullets:
            if b.is_alive and overlaps(b.hitbox(), hb):
                b.is_alive = False
                player.hit()

        # Coffee pickup
        body = player.body()
        for c in pickups:
            if overlaps(c, body):
                c.is_alive = False
                if player.focus < PLAYER_FOCUS:
                    player.focus += 1
                    FloatText(c.x + 4, c.y, "+1 FOCUS", 11)
                else:
                    App.stats["loc"] += 500
                    FloatText(c.x + 4, c.y, "+500 LOC", 10)
                sfx(3, 5)

        for group in (bullets, shots, effects, pickups):
            cleanup(group)

        if self.toast_timer > 0:
            self.toast_timer -= 1
        if self.banner_timer > 0:
            self.banner_timer -= 1
        if self.shake > 0:
            self.shake -= 1

        # PM dies independently; game ends when manager is done
        if self.pm.active and self.pm.hp <= 0 and not getattr(self, '_pm_died', False):
            self._pm_died = True
            App.instance.banner("PM REMOVED FROM STAKEHOLDERS", 11, 50)
            FloatText(self.pm.x, self.pm.y - 12, "removed from cal invite", 9)
        if boss.hp <= 0:
            self.finish(SCENE_WIN)
        elif player.focus <= 0:
            self.finish(SCENE_LOSE)

    def finish(self, scene):
        self.scene = scene
        self._pm_died = False
        self.end_timer = 0
        self.shake = 0
        pyxel.stop()
        if scene == SCENE_WIN:
            for b in bullets:
                b.is_alive = False
            cleanup(bullets)
            for _ in range(8):
                Spark(self.boss.x + pyxel.rndf(-14, 14), self.boss.y + pyxel.rndf(-14, 14), 10)
            sfx(3, 6)
        else:
            sfx(3, 7)

    # --- draw --------------------------------------------------------------

    def draw(self):
        pyxel.cls(1)
        if self.shake > 0:
            pyxel.camera(pyxel.rndi(-2, 2), pyxel.rndi(-2, 2))
        self.draw_office()

        if self.scene == SCENE_TITLE:
            pyxel.camera()
            self.draw_title()
            return

        if self.scene == SCENE_L2_INTRO:
            pyxel.camera()
            self.draw_l2_intro()
            return

        self.boss.draw()
        if self.pm.active and self.pm.hp > 0:
            self.pm.draw()
        for group in (pickups, shots, bullets, effects):
            for e in group:
                e.draw()
        if self.scene == SCENE_PLAY or self.scene == SCENE_WIN:
            self.player.draw()
        pyxel.camera()
        self.draw_hud()

        if self.scene == SCENE_WIN:
            if App.level == 1:
                self.draw_end("SPRINT COMPLETE", 10, "ok let's take this offline")
            else:
                self.draw_end("FEATURE SHIPPED!", 11, WIN_LINE)
        elif self.scene == SCENE_LOSE:
            self.draw_end("PULLED INTO A MEETING", 8, LOSE_LINE)

    def draw_office(self):
        off = (pyxel.frame_count // 2) % 20
        is_kitchen = App.level >= 2 and self.scene != SCENE_TITLE

        if is_kitchen:
            # Level 2: The Kitchen — warm wood tones, coffee machine backdrop
            for y in range(-20, H, 16):
                for x in range(0, W, 32):
                    shade = 4 if ((x // 32) + (y // 16)) % 3 == 0 else 5
                    pyxel.rect(x, y + off, 32, 16, shade)
            # Counter/bar along the top behind bosses
            pyxel.rect(0, 42, W, 6, 7)   # countertop (light gray)
            pyxel.rect(0, 48, W, 3, 5)   # counter edge shadow
            # Coffee machine on the back wall (left side)
            mx = 12
            my = 20
            pyxel.rect(mx, my, 16, 22, 0)       # body (dark)
            pyxel.rect(mx + 1, my + 1, 14, 8, 5)  # display panel
            pyxel.text(mx + 2, my + 3, "BREW", 7)
            pyxel.rect(mx + 3, my + 10, 4, 6, 6)   # left spout housing
            pyxel.rect(mx + 9, my + 10, 4, 6, 6)   # right spout housing
            pyxel.pset(mx + 5, my + 12, 7)          # drip indicator
            pyxel.pset(mx + 5, my + 13, 8 if (pyxel.frame_count // 8) % 2 == 0 else 7)
            pyxel.rect(mx + 4, my + 16, 8, 3, 13)   # cup tray
            # Steam wisps from machine
            steam_x = mx + 5
            for i in range(3):
                sy = my - 2 - i * 3 - (pyxel.frame_count // 4 + i * 7) % 6
                sx = steam_x + int(math.sin(pyxel.frame_count * 0.08 + i) * 2)
                pyxel.pset(sx, sy, 7 if i < 2 else 13)
            # Mugs on the counter (right side)
            for mug_i in range(4):
                mug_x = W - 60 + mug_i * 14
                mug_y = 44
                pyxel.rect(mug_x, mug_y, 5, 6, [7, 8, 9, 10][mug_i])  # colored mugs
                pyxel.pset(mug_x + 5, mug_y + 2, [7, 8, 9, 10][mug_i])  # handle
            # Fridge on the right wall
            fx = W - 24
            pyxel.rect(fx, my, 18, 30, 7)       # white fridge body
            pyxel.line(fx + 9, my, fx + 9, my + 30, 6)  # door split
            pyxel.rect(fx + 2, my + 5, 4, 2, 10)  # magnet
            pyxel.rect(fx + 12, my + 8, 3, 3, 9)   # magnet
            pyxel.text(fx + 1, my + 14, "PIZZA", 6)  # pizza box note on fridge
            # Cubicle dividers (subtle)
            for y2 in range(-40, H, 50):
                yy = y2 + off
                pyxel.rect(0, yy, 4, 2, 13)
                pyxel.rect(W - 4, yy, 4, 2, 13)
            # Warm overlay tint
            pyxel.dither(0.75)
            pyxel.rect(0, 0, W, H, 6)   # slight warm wash (color 6 = brown-ish)
            pyxel.dither(1.0)
        else:
            # Level 1: Open Floor — standard office carpet + cubicles
            for y in range(-20, H, 20):
                for x in range(0, W, 20):
                    if ((x // 20) + ((y + off) // 20)) % 2 == 0:
                        pyxel.rect(x, y + off, 20, 20, 5 if self.scene != SCENE_TITLE else 1)
            for y in range(-40, H, 40):
                yy = y + (pyxel.frame_count // 2) % 40
                pyxel.rect(0, yy, 6, 3, 13)
                pyxel.rect(W - 6, yy, 6, 3, 13)
            pyxel.dither(0.5)
            pyxel.rect(0, 0, W, H, 1)
            pyxel.dither(1.0)

    def draw_hud(self):
        boss, player = self.boss, self.player

        # Boss bar
        pyxel.rect(0, 0, W, 11, 0)
        pyxel.text(3, 3, "URGE TO SYNC", 14)
        bar_x, bar_w = 54, W - 58
        pyxel.rectb(bar_x, 2, bar_w, 7, 13)
        fill = max(0, int((bar_w - 2) * boss.hp / BOSS_HP))
        pyxel.rect(bar_x + 1, 3, fill, 5, 8 if boss.phase >= 4 else 14)

        # PM bar (below boss bar when active and alive)
        if self.pm.active and self.pm.hp > 0:
            pm_bar_y = 12
            pyxel.rect(0, pm_bar_y, W, 9, 0)
            pyxel.text(3, pm_bar_y + 1, "PM SYNC", 9)
            pm_bx, pm_bw = 48, W - 52
            pyxel.rectb(pm_bx, pm_bar_y, pm_bw, 7, 9)
            pm_fill = max(0, int((pm_bw - 2) * self.pm.hp / PM_HP))
            pyxel.rect(pm_bx + 1, pm_bar_y + 1, pm_fill, 5, 9)

        # Slack-style toast from the manager
        if self.toast_timer > 0 and self.scene == SCENE_PLAY:
            msg = self.toast_text
            toast_y = 22 if (self.pm.active and self.pm.hp > 0) else 14
            tw = max(text_w(msg), 48) + 20
            tx = (W - tw) // 2
            pyxel.rect(tx, toast_y, tw, 17, 7)
            pyxel.rectb(tx, toast_y, tw, 17, 13)
            pyxel.blt(tx + 2, toast_y + 1, 0, *SPR_MANAGER, 16, 16, 0, scale=0.9)
            pyxel.text(tx + 18, toast_y + 2, "Your Manager", 2)
            pyxel.text(tx + 18, toast_y + 9, msg, 0)

        # Bottom bar: focus, DND, status, LOC
        pyxel.rect(0, H - 11, W, 11, 0)
        pyxel.text(3, H - 8, "FOCUS", 7)
        for i in range(PLAYER_FOCUS):
            if i < player.focus:
                pyxel.blt(25 + i * 9, H - 10, 0, *SPR_COFFEE, 8, 8, 0)
            else:
                pyxel.rectb(26 + i * 9, H - 8, 6, 5, 5)
        pyxel.text(75, H - 8, "DND", 7)
        for i in range(player.dnd):
            pyxel.rect(89 + i * 6, H - 8, 4, 5, 11)
        if player.status_timer > 0:
            status, col = "In a meeting", 8
        else:
            status, col = "Heads down", 11
        pyxel.circ(112, H - 6, 2, col)
        pyxel.text(117, H - 8, status, 13)
        loc = f"{App.stats['loc']:6}"
        pyxel.text(W - text_w(loc) - 14, H - 8, loc, 10)
        pyxel.text(W - 13, H - 8, "LOC", 13)

        if self.banner_timer > 0:
            big_text(W / 2, H / 2 - 4, self.banner_text, self.banner_col, 2)

    def draw_title(self):
        pyxel.rect(0, 0, W, H, 1)
        self.draw_office()
        bob = math.sin(pyxel.frame_count * 0.05) * 3
        big_text(W / 2, 34, "QUICK SYNC?", 10, 3)
        center_text(56, "two floors of corporate dodging", 13)

        pyxel.blt(W / 2 - 12, 78 + bob, 0, *SPR_MANAGER, 16, 16, 0, scale=2.5)
        # The manager's opening line, cycling
        lines = SYNC_TEXTS + [BIG_CHAT_FULL]
        line = lines[(pyxel.frame_count // 90) % len(lines)]
        bx = W / 2 + 6
        tw = text_w(line) + 6
        bx = min(bx, W - tw - 4)
        pyxel.rect(bx, 64 + bob, tw, 9, 7)
        pyxel.text(bx + 3, 66 + bob, line, 1)

        y = 116
        for keys, desc in [
            ("ARROWS/WASD", "move  (SHIFT: careful)"),
            ("Z / SPACE", "ship code (hold)"),
            ("X", "do not disturb (x4)"),
        ]:
            pyxel.text(30, y, keys, 10)
            pyxel.text(82, y, desc, 7)
            y += 10
        center_text(152, "Dodge the interruptions. Grab coffee.", 13)
        center_text(160, "Drain the manager's urge to sync.", 13)
        if pyxel.frame_count % 40 < 28:
            center_text(178, "- PRESS ENTER -", 7)

    def draw_l2_intro(self):
        pyxel.cls(1)
        self.draw_office()
        pyxel.dither(0.6)
        pyxel.rect(0, 40, W, 120, 0)
        pyxel.dither(1.0)

        big_text(W / 2, 50, "LEVEL 2", 9, 3)
        center_text(72, "The Kitchen", 7)
        center_text(84, "sprint planning edition", 13)

        # Manager + PM sprites side by side
        pyxel.blt(W / 2 - 20, 96, 0, *SPR_MANAGER, 16, 16, 0, scale=2.5)
        pyxel.blt(W / 2 + 8, 100, 0, *SPR_PM, 16, 16, 0, scale=2.0)

        # Speech bubbles
        bob = math.sin(pyxel.frame_count * 0.04) * 2
        pyxel.rect(30, 92 + bob, 56, 9, 7)
        pyxel.text(33, 94 + bob, "brought backup", 1)

        y = 128
        center_text(y, "The PM body-blocks your shots.", 10)
        center_text(y + 9, "Focus fire or dodge around them.", 7)
        if self.end_timer > 90 and pyxel.frame_count % 40 < 28:
            center_text(156, "- PRESS ENTER -", 7)

    def draw_end(self, title, col, line):
        pyxel.dither(0.75)
        pyxel.rect(0, 50, W, 100, 0)
        pyxel.dither(1.0)
        big_text(W / 2, 62, title, col, 2 if len(title) < 18 else 1.5)
        center_text(80, f'"{line}"', 7)
        s = App.stats
        secs = s["frames"] // 60
        rows = [
            ("Lines of code shipped", f"{s['loc']}"),
            ("Interruptions dodged", f"{s['dodged']}"),
            ("Invites declined", f"{s['declined']}"),
            ("Meetings attended", f"{s['meetings']}"),
            ("Time in flow", f"{secs // 60}m {secs % 60:02}s"),
        ]
        y = 96
        for k, v in rows:
            pyxel.text(30, y, k, 13)
            pyxel.text(W - 30 - text_w(v), y, v, 10)
            y += 9
        if self.end_timer > 60 and pyxel.frame_count % 40 < 28:
            center_text(142, "- PRESS ENTER -", 7)


if __name__ == "__main__":
    App()
