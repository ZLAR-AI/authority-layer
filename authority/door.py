"""A knock can arrive without owning the work lock or opening the collection.

The entry service checks a standing class before depositing a one-use, signed
arrival. Only that deposit is imported. It contains no signature of the source,
no original nonce and no identifier from which a presenter can be looked up.
The hearing order is the order of the separate, short admission critical section.
"""
from __future__ import annotations
import os
from .codec import (digest, private_dir, private_read, write_new, sync_dir, verifies,
                    nonce, integer, require, wall, Unavailable, encode, MAX_BYTES)
from .record import valid_packet, ordered


def provision(root):
    folder=private_dir(root/'arrivals',create=True)
    write_new(folder/'order',b'Local order of arrival only.\n')
    private_dir(folder/'pending',create=True)


def enroll(desk,s):
    folder=private_dir(desk.folder/'arrivals')
    election=folder/'eligibility'
    if election.exists():
        return
    # The roster is fixed at enrollment. Replacing it would require another
    # enrollment, which this destination does not offer.
    card={'roles':{'knocker':s['terms']['roles']['knocker']}}
    allowed={'pins':{'book':desk.book},'terms':card,'people':sorted(s['people']),'basis':s['activation']['proposal']}
    raw=desk._encrypt('admission',allowed)
    with ordered(folder):
        if not election.exists():
            write_new(election,raw)


def file_at_door(desk,packet):
    require(valid_packet(packet,desk.book) and packet['body']['op']=='knock'
            and len(encode(packet))<=MAX_BYTES,'a signed knock is required')
    folder=private_dir(desk.folder/'arrivals')
    card=desk._decrypt('admission',private_read(folder/'eligibility'))
    with ordered(folder):
        at=wall()
        pending=private_dir(folder/'pending')
        serial=1+max((int(x.split('-')[0]) for x in os.listdir(pending)),default=0)
        name=f'{serial:020d}-'+nonce()
        accepted=desk._normalize(card,packet,at)
        delivery={'basis':card['basis'],'act':accepted,'arrival':at}
        write_new(pending/name,desk._encrypt(['admission',name],delivery))
    # This reply belongs to the presenter. It is not stored with the knock.
    credit=bool(accepted['body']['standing'] and accepted['body']['data'])
    receipt=desk._keys[0].sign('door-receipt',{'book':desk.book,'request':digest(packet),
                'received':at,'standing':credit,'charge':0,'determination':False,
                'status':'received for processing' if credit else 'no credited knock'})
    return receipt,digest(accepted)


def snapshot(desk):
    root=private_dir(desk.folder/'arrivals')
    folder=private_dir(root/'pending')
    with ordered(root):
        return sorted(os.listdir(folder))


def read(desk,name,proposal):
    path=desk.folder/'arrivals'/'pending'/name
    item=desk._decrypt(['admission',name],private_read(path))
    if (item['basis']!=proposal or not integer(item['arrival'],1)
            or not verifies(item['act'],desk.pins['services'][0],'arrival')
            or item['act']['body']['at']!=item['arrival']
            or item['act']['body']['book']!=desk.book):
        raise Unavailable('no verified standing gate')
    return item


def retire(desk,names):
    if names:
        folder=private_dir(desk.folder/'arrivals')
        with ordered(folder):
            for name in names:
                (folder/'pending'/name).unlink()
            sync_dir(folder/'pending')
