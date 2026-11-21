while pgrep -f "label_dir.sh ../mut1" >/dev/null || pgrep -f "label_rev.sh ../mut1" >/dev/null; do sleep 15; done
./label_rev.sh ../mut2 ../labels/mut2 &
sleep 20
for p in ../mut2/*.patch; do id=$(basename $p .patch); [ -f ../labels/mut2/$id.json ] || [ -f ../labels/mut2/$id.lock ] || { touch ../labels/mut2/$id.lock; ./label.sh $p ../labels/mut2/$id.json; rm -f ../labels/mut2/$id.lock; }; done
wait
./label.sh /home/user/blast-radius/sample/commits/f4bn.patch ../labels/sample/f4bn.json
