import argparse
import base64
import json
import pxsol
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--net', type=str, choices=['develop', 'mainnet', 'testnet'], default='develop')
# p8V8v44Rw6Y7sQz7fKwHp7qV21euAsNM7y46oK1gi7r
parser.add_argument('--prikey', type=str, default='FSWHwJcUMiaG2yb5PpbnMuE6fiBcmokN6FRLENb2ZNy3')
parser.add_argument('args', nargs='+')
args = parser.parse_args()

# 配置网络环境（指定可靠的RPC节点）
RPC_CONFIGS = {
    'develop': 'http://127.0.0.1:8899',
    'mainnet': 'https://api.mainnet-beta.solana.com',
    'testnet': 'https://api.testnet.solana.com'
}

# 部署程序所需的最小余额（单位：SOL）
MIN_DEPLOY_BALANCE = 10  # 预留足够的租金+手续费

if args.net == 'develop':
    pxsol.config.current = pxsol.config.develop
if args.net == 'mainnet':
    pxsol.config.current = pxsol.config.mainnet
if args.net == 'testnet':
    pxsol.config.current = pxsol.config.testnet
pxsol.config.current.log = 1


def call(c: str):
    return subprocess.run(c, check=True, shell=True)


def info_save(k: str, v: str) -> None:
    with open('res/info.json', 'r') as f:
        info = json.load(f)
    info[k] = v
    with open('res/info.json', 'w') as f:
        json.dump(info, f, indent=4)


def info_load(k: str) -> str:
    with open('res/info.json', 'r') as f:
        info = json.load(f)
    return info[k]

def get_sol_balance(wallet: pxsol.wallet.Wallet) -> float:
    """获取钱包余额（单位：SOL）"""
    try:
        balance_lamports = wallet.sol_balance()
        balance_sol = balance_lamports / 10**9  # 1 SOL = 10^9 lamports
        pxsol.log.debugln(f"当前账户余额: {balance_sol:.4f} SOL (地址: {wallet.pubkey.base58()})")
        return balance_sol
    except Exception as e:
        pxsol.log.errorln(f"查询余额失败: {e}")
        raise


def add_sol_balance(wallet: pxsol.wallet.Wallet):
    """自动补充余额（仅测试网/开发网，主网需手动转账）"""
    current_balance = get_sol_balance(wallet)
    if current_balance >= MIN_DEPLOY_BALANCE:
        pxsol.log.debugln(f"余额充足（{current_balance:.4f} SOL ≥ {MIN_DEPLOY_BALANCE} SOL），无需补充")
        return

    # 计算需要补充的余额（多领一些，避免再次不足）
    need_sol = MIN_DEPLOY_BALANCE - current_balance + 0.1  # 额外加0.1 SOL备用
    pubkey = wallet.pubkey.base58()

    if args.net == 'testnet':
        # 测试网：自动领空投
        pxsol.log.debugln(f"测试网余额不足，领取 {need_sol} SOL 空投...")
        try:
            # 调用solana airdrop命令领测试网代币
            call(f"solana airdrop {need_sol} {pubkey} --url {RPC_CONFIGS['testnet']}")
            # 重新查询余额
            new_balance = get_sol_balance(wallet)
            pxsol.log.debugln(f"空投成功，最新余额: {new_balance:.4f} SOL")
        except Exception as e:
            pxsol.log.errorln(f"测试网空投失败: {e}")
            raise
    elif args.net == 'develop':
        # 本地开发网：自动领空投（solana-test-validator需先启动）
        pxsol.log.debugln(f"本地开发网余额不足，领取 {need_sol} SOL 空投...")
        try:
            call(f"solana airdrop {need_sol} {pubkey} --url {RPC_CONFIGS['develop']}")
            new_balance = get_sol_balance(wallet)
            pxsol.log.debugln(f"开发网空投成功，最新余额: {new_balance:.4f} SOL")
        except Exception as e:
            pxsol.log.errorln(f"开发网空投失败，请先启动solana-test-validator: {e}")
            raise
    elif args.net == 'mainnet':
        # 主网：提示手动转账，不自动操作（避免资产风险）
        raise ValueError(
            f"主网账户余额不足！当前{current_balance:.4f} SOL，需至少{MIN_DEPLOY_BALANCE} SOL。\n"
            f"请手动向地址 {pubkey} 转账至少 {need_sol} SOL 后重试。"
        )



def deploy():
    # Deploy program
    # user = pxsol.wallet.Wallet(pxsol.core.PriKey.base58_decode(args.prikey))
    # call('cargo build-sbf -- -Znext-lockfile-bump')
    # pxsol.log.debugln(f'main: deploy program')
    # with open('target/deploy/pxsol_ss.so', 'rb') as f:
    #     data = bytearray(f.read())
    # prog_pubkey = user.program_deploy(data)
    # pxsol.log.debugln(f'main: deploy program pubkey={prog_pubkey}')
    # info_save('pubkey', prog_pubkey.base58())
    """部署Solana程序，增加前置校验和详细日志"""
    # 1. 校验私钥有效性
    try:
        prikey_bytes = pxsol.core.PriKey.base58_decode(args.prikey)
        user = pxsol.wallet.Wallet(prikey_bytes)
        pxsol.log.debugln(f"钱包地址: {user.pubkey.base58()}")
    except Exception as e:
        pxsol.log.errorln(f"私钥解析失败: {e}")
        raise

    # 2. 校验账户余额（关键！部署需要足够SOL支付手续费+程序存储费用）
    add_sol_balance(user)
    # 3. 编译程序（SBF格式）
    pxsol.log.debugln("开始编译程序...")
    call('cargo build-sbf -- -Znext-lockfile-bump')

    # 4. 读取编译后的程序文件
    with open('target/deploy/pxsol_ss.so', 'rb') as f:
        data = bytearray(f.read())

    # 5. 部署程序
    pxsol.log.debugln("开始部署程序...")
    prog_pubkey = user.program_deploy(data)
    pxsol.log.debugln(f"程序部署成功！公钥: {prog_pubkey.base58()}")

    # 6. 保存部署结果
    info_save('pubkey', prog_pubkey.base58())


def update():
    # Update program
    user = pxsol.wallet.Wallet(pxsol.core.PriKey.base58_decode(args.prikey))
    prog_pubkey = pxsol.core.PubKey(pxsol.base58.decode(info_load('pubkey')))
    call('cargo build-sbf -- -Znext-lockfile-bump')
    pxsol.log.debugln(f'main: update mana')
    with open('target/deploy/pxsol_ss.so', 'rb') as f:
        data = bytearray(f.read())
    user.program_update(prog_pubkey, data)


def save():
    user = pxsol.wallet.Wallet(pxsol.core.PriKey.base58_decode(args.prikey))
    prog_pubkey = pxsol.core.PubKey.base58_decode(info_load('pubkey'))
    data_pubkey = prog_pubkey.derive_pda(user.pubkey.p)
    rq = pxsol.core.Requisition(prog_pubkey, [], bytearray())
    rq.account.append(pxsol.core.AccountMeta(user.pubkey, 3))
    rq.account.append(pxsol.core.AccountMeta(data_pubkey, 1))
    rq.account.append(pxsol.core.AccountMeta(pxsol.program.System.pubkey, 0))
    rq.account.append(pxsol.core.AccountMeta(pxsol.program.SysvarRent.pubkey, 0))
    rq.data = bytearray(args.args[1].encode())
    tx = pxsol.core.Transaction.requisition_decode(user.pubkey, [rq])
    tx.message.recent_blockhash = pxsol.base58.decode(pxsol.rpc.get_latest_blockhash({})['blockhash'])
    tx.sign([user.prikey])
    txid = pxsol.rpc.send_transaction(base64.b64encode(tx.serialize()).decode(), {})
    pxsol.rpc.wait([txid])
    r = pxsol.rpc.get_transaction(txid, {})
    for e in r['meta']['logMessages']:
        print(e)


def load():
    user = pxsol.wallet.Wallet(pxsol.core.PriKey.base58_decode(args.prikey))
    prog_pubkey = pxsol.core.PubKey.base58_decode(info_load('pubkey'))
    data_pubkey = prog_pubkey.derive_pda(user.pubkey.p)
    info = pxsol.rpc.get_account_info(data_pubkey.base58(), {})
    print(base64.b64decode(info['data'][0]).decode())


if __name__ == '__main__':
    eval(f'{args.args[0]}()')
