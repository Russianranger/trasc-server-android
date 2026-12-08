// Included immediately before Client::Process() in the qualified Linux zone.
// The launcher's private, per-server mailbox is optional. Only the zone's game
// thread is allowed to evaluate a request and run the normal move handler.
#pragma once

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <sstream>
#include <string>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

namespace TrascInventoryMove {

static_assert(EQ::invslot::EQUIPMENT_BEGIN == 0 && EQ::invslot::GENERAL_BEGIN == 23 &&
              EQ::invslot::GENERAL_END == 32 && EQ::invslot::slotCursor == 33 &&
              EQ::invbag::GENERAL_BAGS_BEGIN == 4010 && EQ::invbag::SLOT_COUNT == 200,
              "TRASC inventory layout does not match this server");

struct Endpoint {
    int slot = -1;
    std::int64_t item = 0, charges = 0, parent = 0;
};

struct Request {
    std::string nonce;
    std::int64_t expires = 0, character = 0, zone_id = 0;
    Endpoint from, to;
};

inline bool ValidSlot(const Endpoint& p)
{
    const bool top = p.slot >= EQ::invslot::EQUIPMENT_BEGIN && p.slot <= EQ::invslot::GENERAL_END;
    const bool inside = p.slot >= EQ::invbag::GENERAL_BAGS_BEGIN && p.slot <= EQ::invbag::GENERAL_BAGS_END;
    return ((top && p.parent == 0) || (inside && p.parent > 0 && p.parent <= UINT32_MAX)) &&
           p.item >= 0 && p.item <= UINT32_MAX && p.charges >= -1 && p.charges <= INT16_MAX &&
           (p.item || !p.charges);
}

inline bool Parse(const std::string& line, Request& r)
{
    if (line.empty() || line.size() > 256 || line.back() != '\n' ||
        line.find('\n') != line.size() - 1) return false;
    std::istringstream input(line);
    std::string tag, extra;
    if (!(input >> tag >> r.nonce >> r.expires >> r.character >> r.zone_id
          >> r.from.slot >> r.from.item >> r.from.charges
          >> r.to.slot >> r.to.item >> r.to.charges >> r.from.parent >> r.to.parent)) return false;
    return tag == "TRASC1" && r.nonce.size() == 32 &&
           r.nonce.find_first_not_of("0123456789abcdef") == std::string::npos &&
           !(input >> extra);
}

inline bool Matches(const EQ::ItemInstance* item, const Endpoint& end)
{
    return item ? item->GetItem() && item->GetID() == end.item && item->GetCharges() == end.charges
                : end.item == 0;
}

inline const char* Fits(EQ::InventoryProfile& inv, const EQ::ItemInstance* item, const Endpoint& end)
{
    if (end.parent) {
        const auto* bag = inv.GetItem(EQ::InventoryProfile::CalcSlotId(end.slot));
        if (!bag || !bag->GetItem() || !bag->IsClassBag() || bag->GetID() != end.parent ||
            EQ::InventoryProfile::CalcBagIdx(end.slot) >= bag->GetItem()->BagSlots) return "stale";
        if (item && (item->IsClassBag() ||
                     !EQ::InventoryProfile::CanItemFitInContainer(item->GetItem(), bag->GetItem()))) return "fit";
#ifdef TRASC_CUSTOM_INVENTORY
        // The handler checks only the forward direction of this custom rule.
        if (item && !item->IsStackable()) {
            const auto ids = Strings::Split(RuleS(Custom, StackOnlyBags), ",");
            for (const auto& id : ids) {
                if (id == std::to_string(bag->GetID())) return "fit";
            }
        }
#endif
    } else if (item && end.slot <= EQ::invslot::EQUIPMENT_END) {
        if (item->IsClassBag() || !item->IsSlotAllowed(end.slot) ||
            item->GetItem()->ItemType == EQ::item::ItemTypeAugmentation) return "fit";
        if (item->GetItem()->Attuneable && !item->IsAttuned()) return "attune";
        for (int i = EQ::invaug::SOCKET_BEGIN; i <= EQ::invaug::SOCKET_END; ++i) {
            const auto* aug = item->GetAugment(i);
            if (aug && (!aug->GetItem() || (aug->GetItem()->Attuneable && !aug->IsAttuned()))) return "attune";
        }
    }
    return nullptr;
}

inline bool HandsAllowed(Client& c, const Request& r)
{
    using namespace EQ::invslot;
    if (r.from.slot != slotPrimary && r.to.slot != slotPrimary &&
        r.from.slot != slotSecondary && r.to.slot != slotSecondary) return true;
    auto after = [&](int slot) {
        return c.GetInv().GetItem(slot == r.from.slot ? r.to.slot : slot == r.to.slot ? r.from.slot : slot);
    };
    const auto* main_hand = after(slotPrimary);
    const auto* other = after(slotSecondary);
    if (!other) return true;
    if (!other->GetItem() || (other->IsWeapon() && !c.CanThisClassDualWield())) return false;
    if (!main_hand) return true;
    if (!main_hand->GetItem() || main_hand->GetItem()->IsType2HWeapon()) return false;
    const auto type = other->GetItem()->ItemType;
    return type != EQ::item::ItemTypeWindInstrument && type != EQ::item::ItemTypeStringedInstrument &&
           type != EQ::item::ItemTypeBrassInstrument && type != EQ::item::ItemTypePercussionInstrument;
}

inline std::int64_t Now()
{
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

template<class Submit>
const char* Apply(Client& c, const Request& r, Submit submit)
{
    const auto now = Now();
    if (r.expires <= now || r.expires > now + 15000) return "expired";
    if (r.from.slot == r.to.slot || !r.from.item || !ValidSlot(r.from) || !ValidSlot(r.to)) return "invalid";
    if (!c.Connected() || !c.ClientFinishedLoading() || c.IsZoning() || !r.character || !r.zone_id ||
        r.character != c.CharacterID() || r.zone_id != c.GetZoneID()) return "session";
    if (c.IsDead() || c.IsUnconscious() || c.IsCasting() || c.IsStunned() || c.IsMezzed() ||
        c.IsCharmed() || c.GetFeigned() || !c.trade || c.trade->state != TradeNone ||
        c.IsTrader() || c.IsBuyer() || c.IsLooting() || c.GetTradeskillObject() ||
        c.GetMerchantSessionEntityID() || c.GetEngagedWithParcelMerchant()) return "busy";
#ifdef TRASC_CUSTOM_INVENTORY
    if (c.IsOffline() || c.IsShrouded() || c.IsSpiritShrouded() || c.GetNmsVaultMerchant()) return "busy";
#endif
    auto& inv = c.GetInv();
    if (inv.GetItem(EQ::invslot::slotCursor)) return "cursor";
    const auto* src = inv.GetItem(r.from.slot);
    const auto* dst = inv.GetItem(r.to.slot);
    if (!src || !Matches(src, r.from) || !Matches(dst, r.to)) return "stale";
    if (const auto* reason = Fits(inv, src, r.to)) return reason;
    if (const auto* reason = Fits(inv, dst, r.from)) return reason;
    if (!HandsAllowed(c, r)) return "fit";

    // Zero selects the server's whole-instance swap path even for two stacks
    // of the same item. Positive counts can split or merge and are forbidden.
    const auto source_serial = src->GetSerialNumber();
    const auto target_serial = dst ? dst->GetSerialNumber() : 0;
    if (dst && r.from.item == r.to.item && r.from.charges == r.to.charges &&
        source_serial == target_serial) return "invalid";
    MoveItem_Struct move{};
    move.from_slot = r.from.slot;
    move.to_slot = r.to.slot;
    move.number_in_stack = 0;
    EQApplicationPacket packet(OP_MoveItem, reinterpret_cast<const unsigned char*>(&move), sizeof(move));
    submit(&packet);

    // The handler can reject, disconnect, replace instances or run quests.
    // Never dereference pre-handler item pointers here or replay this request.
    if (!c.Connected() || c.IsZoning()) return "uncertain";
    const auto* left = inv.GetItem(r.from.slot);
    const auto* right = inv.GetItem(r.to.slot);
    if (Matches(left, r.to) && Matches(right, r.from) && right &&
        right->GetSerialNumber() == source_serial && (!left || left->GetSerialNumber() == target_serial)) {
        c.SwapItemResync(&move);
        return "ok";
    }
    if (Matches(left, r.from) && Matches(right, r.to) && left &&
        left->GetSerialNumber() == source_serial && (!right || right->GetSerialNumber() == target_serial))
        return "rejected";
    return "uncertain";
}

inline void Reply(const std::string& prefix, const std::string& nonce, const char* status)
{
    const auto result = prefix + ".result";
    const auto tmp = result + ".tmp";
    const auto line = "TRASC1 " + nonce + " " + status + "\n";
    const int fd = ::open(tmp.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return;
    const auto n = ::write(fd, line.data(), line.size());
    const int closed = ::close(fd);
    if (closed || n != static_cast<ssize_t>(line.size()) || ::rename(tmp.c_str(), result.c_str()))
        ::unlink(tmp.c_str());
}

template<class Submit>
void Poll(Client& c, Submit submit)
{
    const char* directory = std::getenv("TRASC_MOVE_DIR");
    const auto id = c.CharacterID();
    if (!directory || directory[0] != '/' || !id || !c.Connected() || !c.ClientFinishedLoading() ||
        c.IsZoning()) return;
    // The zone thread owns this bounded cache. Collisions can only cause an
    // extra check. A player can never starve another player's request.
    using Clock = std::chrono::steady_clock;
    struct Tick { std::uint32_t character; Clock::time_point next; };
    static Tick ticks[64]{};
    auto& tick = ticks[id % 64];
    const auto now = Clock::now();
    if (tick.character == id && now < tick.next) return;
    tick = {id, now + std::chrono::milliseconds(150)};

    const auto base = std::string(directory) + "/" + std::to_string(id);
    const auto request = base + ".req", claimed = base + ".processing";
    const int fd = ::open(request.c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return;
    // Serialize zone handoff. Recheck identity after acquiring the lock: an
    // older poll may have renamed and consumed the file we opened.
    struct stat file{}, entry{};
    if (::flock(fd, LOCK_EX | LOCK_NB) || ::fstat(fd, &file) || !S_ISREG(file.st_mode) ||
        file.st_nlink != 1 || ::lstat(request.c_str(), &entry) ||
        file.st_ino != entry.st_ino || file.st_dev != entry.st_dev ||
        ::rename(request.c_str(), claimed.c_str())) {
        ::close(fd);
        return;
    }
    char bytes[257];
    const auto n = ::read(fd, bytes, sizeof(bytes));
    ::close(fd);
    Request r;
    if (n > 0 && n == file.st_size && Parse(std::string(bytes, static_cast<size_t>(n)), r)) {
        const auto prefix = base + "." + r.nonce;
        // Retain an exclusive replay fence for the lifetime of this server
        // session, independently of the launcher's consumption of the reply.
        const int marker = ::open((prefix + ".used").c_str(), O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC | O_NOFOLLOW, 0600);
        if (marker >= 0) {
            ::close(marker);
            const auto* status = Apply(c, r, submit);
            Reply(prefix, r.nonce, status);
        }
    }
    ::unlink(claimed.c_str());
}

} // namespace TrascInventoryMove
