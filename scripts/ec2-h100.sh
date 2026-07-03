#!/bin/sh
# Run the eval with the sandbox on an 8xH100 EC2 node (p5.48xlarge, ~$55+/hr):
#
#   scripts/ec2-h100.sh --model <model> -T agent=claude-code
#
# Provisions an ephemeral key pair + security group + instance (Deep Learning
# Base AMI: docker + nvidia toolkit preinstalled), points the local docker
# daemon at it over SSH, scps the movie, runs the eval locally (scoring,
# artifact export, and API keys stay on this machine), and terminates
# everything on exit. Requires EC2 IAM permissions and P5 vCPU quota >= 192.
set -eu
cd "$(dirname "$0")/.."

TYPE="${EC2_H100_TYPE:-p5.48xlarge}"
RUN_ID="balenciaga-$$"
AMI=$(aws ssm get-parameter --query Parameter.Value --output text --name \
  /aws/service/deeplearning/ami/x86_64/base-oss-nvidia-driver-gpu-ubuntu-22.04/latest/ami-id)

aws ec2 create-key-pair --key-name "$RUN_ID" --query KeyMaterial --output text > "/tmp/$RUN_ID.pem"
chmod 600 "/tmp/$RUN_ID.pem"
eval "$(ssh-agent -s)" > /dev/null
ssh-add "/tmp/$RUN_ID.pem" 2> /dev/null
SG=$(aws ec2 create-security-group --group-name "$RUN_ID" --description balenciaga-bench --query GroupId --output text)
aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 22 --cidr "$(curl -s https://checkip.amazonaws.com)/32" > /dev/null

INSTANCE=$(aws ec2 run-instances --image-id "$AMI" --instance-type "$TYPE" \
  --key-name "$RUN_ID" --security-group-ids "$SG" \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=500,VolumeType=gp3}' \
  --query 'Instances[0].InstanceId' --output text)

cleanup() {
  echo "terminating $INSTANCE ..."
  aws ec2 terminate-instances --instance-ids "$INSTANCE" > /dev/null
  aws ec2 wait instance-terminated --instance-ids "$INSTANCE"
  aws ec2 delete-security-group --group-id "$SG"
  aws ec2 delete-key-pair --key-name "$RUN_ID"
  rm -f "/tmp/$RUN_ID.pem"
  ssh-agent -k > /dev/null
}
trap cleanup EXIT

aws ec2 wait instance-running --instance-ids "$INSTANCE"
IP=$(aws ec2 describe-instances --instance-ids "$INSTANCE" --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
echo "instance $INSTANCE at $IP; waiting for ssh ..."
SSH_OPTS="-i /tmp/$RUN_ID.pem -o StrictHostKeyChecking=accept-new -o ConnectionAttempts=30"
until ssh $SSH_OPTS "ubuntu@$IP" docker info > /dev/null 2>&1; do sleep 5; done

MOVIE="${BALENCIAGA_MOVIE:-notld-original.mp4}"
[ -f "$MOVIE" ] || uv run python -c "import balenciaga_bench as b; b.movie_mount()"
scp $SSH_OPTS "$MOVIE" "ubuntu@$IP:/home/ubuntu/movie.mp4"

DOCKER_HOST="ssh://ubuntu@$IP" BALENCIAGA_MOVIE=/home/ubuntu/movie.mp4 \
  uv run inspect eval balenciaga_bench.py "$@"
