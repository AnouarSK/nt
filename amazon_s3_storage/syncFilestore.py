# Before we start , Make sure you note down your S3 access key and S3 secret Key.
# 1. AWS Configure
#
# Before we could work with AWS S3. We need to configure it first.
#
#     Install awscli using pip
#
# pip install awscli
#
#     Configure
#
# aws configure
# AWS Access Key ID [None]: input your access key
# AWS Secret Access Key [None]: input your secret access key
# Default region name [None]: input your region
# Default output format [None]: json
#
#     Verifies
#
# aws s3 ls
#
# if you see there is your bucket show up. it mean your configure is correct. Ok, Now let's start with upload file.

import ssl
ssl._create_default_https_context = ssl._create_unverified_context

import os
import boto3

#Config script params

db_name = "enter_your_datbase_name"
os.environ['AWS_ACCESS_KEY_ID'] = "enter_aws_access_key"
os.environ['AWS_SECRET_ACCESS_KEY'] = "enter_aws_secret_key"
region = 'us-east-1'
path = "/home/odoo/data/filestore/" + db_name
bucket_name = "enter_bucket_name"


#Function to get all existing filestore name on S3
def get_s3_files(prefix, bucket, client):
    """
    params:
    - prefix: pattern to match in s3
    - bucket: s3 bucket with target contents
    - client: initialized s3 client object
    return:
    - keys : list of filestore names
    """
    keys = []
    dirs = []
    next_token = ''
    base_kwargs = {
        'Bucket': bucket,
        'Prefix': prefix,
    }
    page = 1
    while next_token is not None:
        print("Page: ", page)
        page+=1
        kwargs = base_kwargs.copy()
        if next_token != '':
            kwargs.update({'ContinuationToken': next_token})
        results = client.list_objects_v2(**kwargs)
        contents = results.get('Contents')
        for i in contents:
            k = i.get('Key')
            if k[-1] != '/':
                keys.append(k)
            else:
                dirs.append(k)
        next_token = results.get('NextContinuationToken')
    return keys

#Initiating S3 object
s3 = boto3.client('s3',region_name=region)

#Get existing filestore count and files on S3
s3_files = get_s3_files(db_name, bucket_name, s3)
# print("Existing Filestore count on S3 bucket :", len(s3_files))

#Upload missing filestore files
for r, d, f in os.walk(path):
    print(r)
    for file in f:
        path = os.path.join(r, file)
        fname = path.split("filestore/")[1]
        if fname not in s3_files:
            s3.upload_file(path, bucket_name, fname)
            print(fname)
print("---Upload Finish-----")


######################################################
# result = s3.get_bucket_acl(Bucket=bucket_name)
# print(json.dumps(result, indent=4))

# result = s3.get_bucket_policy(Bucket=bucket_name)
# print(json.dumps(result, indent=4))
######################################################
# response = s3.list_buckets()

# print('Existing buckets:')
# for bucket in response['Buckets']:
#     print(f'  {bucket["Name"]}')
######################################################
