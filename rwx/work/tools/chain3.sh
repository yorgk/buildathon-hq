while pgrep -f chain2.sh >/dev/null; do sleep 15; done
./label_rev.sh ../mut3 ../labels/mut3 &
sleep 20
for p in ../mut3/*.patch; do id=$(basename $p .patch); [ -f ../labels/mut3/$id.json ] || [ -f ../labels/mut3/$id.lock ] || { touch ../labels/mut3/$id.lock; ./label.sh $p ../labels/mut3/$id.json; rm -f ../labels/mut3/$id.lock; }; done
wait
./label_rev.sh ../mut1 ../labels/mut1 &
sleep 20
./label_dir.sh ../mut1 ../labels/mut1
wait
