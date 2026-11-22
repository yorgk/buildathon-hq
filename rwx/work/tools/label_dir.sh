# usage: label_dir.sh <patchdir> <labeldir>   (waits for any earlier labeling loop)
while pgrep -f label_samples.sh >/dev/null; do sleep 10; done
for p in $1/*.patch; do id=$(basename $p .patch); [ -f $2/$id.json ] || [ -f $2/$id.lock ] || ./label.sh $p $2/$id.json; done
