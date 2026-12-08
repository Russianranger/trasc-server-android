// Host model for the adapter contract. No substitute implementation of SwapItem:
// the fixture records the exact OP_MoveItem, then models the server's response.
#include <cassert>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <thread>
#include <vector>
#include <sys/wait.h>
#include <unistd.h>

namespace EQ {
namespace invslot {
enum { EQUIPMENT_BEGIN = 0, slotPrimary = 13, slotSecondary = 14, EQUIPMENT_END = 22,
       GENERAL_BEGIN = 23, GENERAL_END = 32, slotCursor = 33 };
}
namespace invbag { enum { GENERAL_BAGS_BEGIN = 4010, GENERAL_BAGS_END = 6009, SLOT_COUNT = 200 }; }
namespace invaug { enum { SOCKET_BEGIN = 0, SOCKET_END = 5 }; }
namespace item {
enum { ItemTypeAugmentation = 54, ItemTypeWindInstrument = 23, ItemTypeStringedInstrument = 24,
       ItemTypeBrassInstrument = 25, ItemTypePercussionInstrument = 26 };
}
struct ItemData {
    int BagSlots = 0, BagSize = 4, Size = 1, ItemType = 0;
    bool Attuneable = false, two = false;
    bool IsType2HWeapon() const { return two; }
};
struct ItemInstance {
    ItemData data{};
    unsigned id;
    int count, serial;
    bool equipped = false, allowed = true, weapon = false;
    ItemInstance* aug = nullptr;
    ItemInstance(unsigned i, int n, int s) : id(i), count(n), serial(s) {}
    const ItemData* GetItem() const { return &data; }
    unsigned GetID() const { return id; }
    int GetCharges() const { return count; }
    int GetSerialNumber() const { return serial; }
    bool IsClassBag() const { return data.BagSlots > 0; }
    bool IsStackable() const { return count > 1; }
    bool IsSlotAllowed(int) const { return allowed; }
    bool IsAttuned() const { return equipped; }
    bool IsWeapon() const { return weapon; }
    const ItemInstance* GetAugment(int idx) const { return idx == 2 ? aug : nullptr; }
};
struct InventoryProfile {
    std::map<int,ItemInstance*> slots;
    ItemInstance* GetItem(int slot) { return slots.count(slot) ? slots.at(slot) : nullptr; }
    static int CalcSlotId(int slot) { return 23 + (slot - 4010) / 200; }
    static int CalcBagIdx(int slot) { return (slot - 4010) % 200; }
    static bool CanItemFitInContainer(const ItemData* what, const ItemData* bag) { return what->Size <= bag->BagSize; }
};
}
#ifdef TRASC_CUSTOM_INVENTORY
#define RuleS(group, rule) "899"
namespace Strings {
std::vector<std::string> Split(const std::string& s, const char*) { return {s}; }
}
#endif

struct MoveItem_Struct { unsigned from_slot, to_slot, number_in_stack; };
enum { OP_MoveItem = 5, TradeNone = 0 };
struct EQApplicationPacket {
    MoveItem_Struct move{};
    EQApplicationPacket(int op, const unsigned char* data, size_t n) {
        assert(op == OP_MoveItem && n == sizeof(move));
        std::memcpy(&move, data, n);
        assert(move.number_in_stack == 0);
    }
};
struct Trade { int state = TradeNone; };
struct Client {
    EQ::InventoryProfile inv;
    Trade trading;
    Trade *trade = &trading;
    bool connected = true, casting = false, zoning = false, shroud = false;
    unsigned id = 19;
    int resyncs = 0;
    bool Connected() { return connected; }
    bool ClientFinishedLoading() { return true; }
    bool IsZoning() { return zoning; }
    unsigned CharacterID() { return id; }
    unsigned GetZoneID() { return 25; }
    bool IsDead() { return false; }
    bool IsUnconscious() { return false; }
    bool IsCasting() { return casting; }
    bool IsStunned() { return false; }
    bool IsMezzed() { return false; }
    bool IsCharmed() { return false; }
    bool GetFeigned() { return false; }
    bool IsTrader() { return false; }
    bool IsBuyer() { return false; }
    bool IsLooting() { return false; }
    bool GetTradeskillObject() { return false; }
    int GetMerchantSessionEntityID() { return 0; }
    bool GetEngagedWithParcelMerchant() { return false; }
    bool CanThisClassDualWield() { return false; }
#ifdef TRASC_CUSTOM_INVENTORY
    bool IsOffline() { return false; }
    bool IsShrouded() { return shroud; }
    bool IsSpiritShrouded() { return false; }
    bool GetNmsVaultMerchant() { return false; }
#endif
    EQ::InventoryProfile& GetInv() { return inv; }
    void SwapItemResync(MoveItem_Struct *m) { assert(m->number_in_stack == 0); ++resyncs; }
};

#include "../backend/trasc_inventory_move.h"

int main(int argc, char** argv)
{
    using namespace TrascInventoryMove;
    assert(argc == 2);
    const std::string path = std::string(argv[1]) + "/19";
    const std::string nonce(32, 'd');
    auto wire = [&](const std::string& token) {
        return "TRASC1 " + token + " " + std::to_string(Now() + 10000) + " 19 25 24 50 20 4013 60 7 0 99\n";
    };
    Request req;
    assert(!Parse(wire("../invalid"), req));
    assert(!Parse(wire(nonce) + "1\n", req));
    assert(!Parse(wire(nonce) + wire(nonce), req));
    assert(!Parse(std::string(257, 'x'), req));
    assert(Parse(wire(nonce), req));
    EQ::ItemInstance stack(50,20,101), bag(99,1,102), item(60,7,103), augment(1,1,104);
    bag.data.BagSlots = 8;
    Client c;
    auto& slots = c.inv.slots;
    slots = {{23,&bag}, {24,&stack}, {4013,&item}};
    int calls = 0;
    auto swap = [&](EQApplicationPacket* p) {
        ++calls;
        std::swap(slots[p->move.from_slot], slots[p->move.to_slot]);
    };
    auto test = [&](const Request& r, const std::string& want) {
        const int before = calls;
        assert(Apply(c,r,swap) == want);
        assert(calls == before + int(want == "ok"));
    };
    auto stale = req;
    stale.from.charges = 19; test(stale,"stale");
    stale = req; stale.to.item = 61; test(stale,"stale");
    stale = req; stale.to.parent = 87; test(stale,"stale");
    stale = req; stale.to.slot = 4018; stale.to.item = stale.to.charges = 0; test(stale,"stale");
    stale = req; stale.to.parent = 0; test(stale,"invalid");
    stale = req; stale.to = stale.from; test(stale,"invalid");
    stale = req; stale.zone_id = 22; test(stale,"session");
    stale = req; stale.character = 20; test(stale,"session");
    stale = req; stale.expires = 0; test(stale,"expired");
    stale = req; stale.expires = Now() + 90000; test(stale,"expired");
    for (int slot : {-1,33,2000,2500,3000,4000,6009+1,32767,65536}) {
        stale = req; stale.to = {slot,0,0,0}; test(stale,"invalid");
    }
    c.casting = true; test(req,"busy"); c.casting = false;
    c.zoning = true; test(req,"session"); c.zoning = false;
    c.trading.state = 1; test(req,"busy"); c.trading.state = TradeNone;
    slots[33] = &item; test(req,"cursor"); slots.erase(33);
    bag.data.BagSize = 0; test(req,"fit");
    stale = req; std::swap(stale.from,stale.to); test(stale,"fit");
    bag.data.BagSize = 4;
    stale = req; stale.from = {23,99,1,0}; test(stale,"fit");
    stale = req; stale.to = {2,0,0,0};
    stack.allowed = false; test(stale,"fit"); stack.allowed = true;
    stack.data.Attuneable = true; test(stale,"attune"); stack.data.Attuneable = false;
    augment.data.Attuneable = true; stack.aug = &augment; test(stale,"attune"); stack.aug = nullptr;
    slots[14] = &item; stack.data.two = true; stale.to.slot = 13; test(stale,"fit");
    slots.erase(14); stack.data.two = false;
#ifdef TRASC_CUSTOM_INVENTORY
    c.shroud = true; test(req,"busy"); c.shroud = false;
    bag.id = 899; stack.count = 1;
    stale = req; stale.from.charges = 1; stale.to.parent = 899; test(stale,"fit");
    bag.id = 99; stack.count = 20;
#endif
    assert(std::string(Apply(c,req,[](EQApplicationPacket*){})) == "rejected");
    assert(std::string(Apply(c,req,[&](EQApplicationPacket*){c.connected = false;})) == "uncertain");
    c.connected = true;
    assert(c.resyncs == 0 && calls == 0);
    stale = req; stale.to = {32,0,0,0}; test(stale,"ok");
    assert(!slots[24] && slots[32] == &stack && stack.count == 20);
    std::swap(stale.from,stale.to);
    stale.from.item = 50; stale.from.charges = 20; stale.to.item = stale.to.charges = 0; test(stale,"ok");
    // Two stacks of the same item must exchange intact, never partially merge.
    item.id = 50; stale = req; stale.to.item = 50; test(stale,"ok");
    assert(slots[24] == &item && item.count == 7 && slots[4013] == &stack && stack.count == 20);
    std::swap(slots[24], slots[4013]); item.id = 60;
    auto poll = [&] { Poll(c,swap); };
    unsetenv("TRASC_MOVE_DIR");
    std::ofstream(path + ".req") << wire(nonce);
    poll(); assert(calls == 3);
    setenv("TRASC_MOVE_DIR",argv[1],1);
    poll();
    assert(calls == 4 && c.resyncs == 4 && slots[24] == &item && slots[4013] == &stack);
    std::string line;
    std::getline(std::ifstream(path + "." + nonce + ".result"),line);
    assert(line == "TRASC1 " + nonce + " ok");
    assert(access((path + ".processing").c_str(), F_OK) != 0);
    assert(access((path + ".req").c_str(), F_OK) != 0);
    std::swap(slots[24],slots[4013]);
    std::ofstream(path + ".req") << wire(nonce);
    std::this_thread::sleep_for(std::chrono::milliseconds(165));
    poll();
    assert(calls == 4 && access((path + ".req").c_str(), F_OK) != 0);
    // Two zone processes may see the same request during handoff. Only one can dispatch.
    const std::string other(32, 'a');
    std::ofstream(path + ".req") << wire(other);
    std::this_thread::sleep_for(std::chrono::milliseconds(165));
    const auto child = fork(); assert(child >= 0);
    poll();
    if (child == 0) _exit(calls - 4);
    int result = 0;
    assert(waitpid(child, &result, 0) == child && WIFEXITED(result));
    assert(calls - 4 + WEXITSTATUS(result) == 1);
    return 0;
}
