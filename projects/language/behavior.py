"""Check concrete predicates and template positions without importing project code."""
import ast, gettext, hashlib, io, operator
from check_catalogs import ensure

COMPARE = {ast.Gt:operator.gt, ast.LtE:operator.le, ast.GtE:operator.ge, ast.Lt:operator.lt}

def unique(nodes, label):
    values=list(nodes)
    ensure(len(values)==1, (label,len(values)))
    return values[0]

def method(text, name):
    tree = ast.parse(text)
    owner='Event' if name=='allow_delete' else 'BasePaymentProvider'
    cls=unique((n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==owner),owner)
    return unique((node for node in cls.body
                   if isinstance(node,ast.FunctionDef) and node.name==name), name)

def price_comparison(fn, lhs, setting):
    node = unique((x for x in ast.walk(fn) if isinstance(x,ast.Compare) and
                   ast.unparse(x.left)==lhs and len(x.ops)==1 and
                   ast.unparse(x.comparators[0])=='Decimal(self.settings.'+setting+')'),
                  (fn.name,lhs,setting))
    return COMPARE[type(node.ops[0])], node.lineno, ast.unparse(node)

def billing(blobs):
    t=blobs['src/pretix/base/payment.py'].decode('utf8')
    choice=method(t,'is_allowed')
    change=method(t,'order_change_allowed')
    allowed, line, label = price_comparison(choice,'total','_total_max')
    minimum, mline, mlabel = price_comparison(choice,'total','_total_min')
    block, after, clabel = price_comparison(change,'ps','_total_max')
    ensure('ps = order.pending_sum' in ast.unparse(change),'payment change input')
    ensure(any(isinstance(n,ast.If) and n.lineno==after and
               ast.unparse(n.body[0])=='return False' for n in ast.walk(change)),'rejection branch')
    tests=[dict(amount=v,maximum_pass=allowed(v,100),minimum_pass=minimum(v,100)) for v in (99,100,101)]
    ensure([q['maximum_pass'] for q in tests]==[True,True,False],'maximum direction')
    ensure([q['minimum_pass'] for q in tests]==[False,True,True],'minimum direction')
    ensure(not block(101-5,100),'remaining balance counterexample')
    return dict(ids=['TPMAX','P86380'],limit=100,operators={line:label,mline:mlabel,after:clabel},
                examples=tests,method_change=dict(total=101,paid=5,remainder=96,maximum_pass=not block(96,100)),
                scope='Initial after-tax amount excludes this method fee. Later changes compare outstanding balance. Other conditions are independent.')

def deletion(blobs):
    p='src/pretix/base/models/event.py'
    fn=method(blobs[p].decode('utf8'),'allow_delete')
    ret=unique((x for x in fn.body if isinstance(x,ast.Return)),'deletion return')
    expected='not self.orders.exists() and (not self.invoices.exists())'
    ensure(ast.dump(ret.value)==ast.dump(ast.parse(expected,mode='eval').body),'event predicate changed')
    controller=blobs['src/pretix/control/views/event.py'].decode('utf8')
    ensure('if not self.request.event.allow_delete():' in controller and 'except ProtectedError' in controller,
           'event deletion guard')
    cases=[dict(orders_present=bool(o),invoices_present=bool(i),initial_gate_pass=not o and not i)
           for o in (False,True) for i in (False,True)]
    return dict(ids=['Apretixfr0-3600'],file=p,line=ret.lineno,expression=ast.unparse(ret.value),examples=cases,
                scope='The initial check is about records still present. Deletion can encounter additional restrictions.')

def webhook(blobs,z,edits):
    path='src/pretix/api/webhooks.py'
    t=ast.parse(blobs[path].decode('utf8'))
    labels={}
    for node in ast.walk(t):
        if not isinstance(node,ast.Call) or ast.unparse(node.func)!='ParametrizedOrderWebhookEvent':
            continue
        if len(node.args)<2 or not isinstance(node.args[0],ast.Constant):
            continue
        key=node.args[0].value
        if key not in ('pretix.event.order.refund.done','pretix.event.order.refund.canceled','pretix.event.order.refund.failed'):
            continue
        source=node.args[1].args[0]
        ensure(isinstance(source,ast.Constant),'refund label')
        labels[key.rsplit('.',1)[1]]=source.value
    ensure(set(labels)=={'done','canceled','failed'},'three webhook branches')
    old=gettext.GNUTranslations(io.BytesIO(z.read(edits['P86260']['mo'])))
    original={k:old.gettext(v) for k,v in labels.items()}
    proposed=dict(original)
    for k,code in [('canceled','P86260'),('failed','P86271')]:
        ensure(edits[code]['source']==labels[k],'event binding')
        proposed[k]=edits[code]['fix']
    ensure(len(set(original.values()))==1 and len(set(proposed.values()))==3,'webhook labels')
    return dict(ids=['P86260','P86271'],original=original,proposed=proposed,english=labels,
                scope='Selector wording only. A separate machine identifier remains visible.')


def warnings(blobs,z,edits):
    path='weblate/templates/js/git-status.html'
    posted='weblate/templates/snippets/repository-action-confirm.html'
    old=z.read(path)
    now=blobs[path]
    ensure('{{ data_loss }}' in blobs[posted].decode('utf8'),'dialog no longer includes data-loss text')
    results=[]
    for key in ('WR1','WR2','WR3','WR4','WR5','WR6'):
        item=edits[key]
        def positions(data):
            return [n for n,line in enumerate(data.decode('utf8').splitlines(),1)
                    if ('translate "'+item['source']+'"') in line]
        release=positions(old)
        repository=positions(now)
        ensure(release and repository,('missing literal',key))
        if key in ('WR2','WR4'):
            ensure(len(release)==1 and len(repository)==2,'warning repetition')
            ensure('translate "'+item['source']+'" as action_data_loss' in now.decode('utf8'),'dialog translation')
        results.append(dict(id=key,wheel_lines=release,commit_lines=repository))
    return dict(template=path,wheel_sha256=hashlib.sha256(old).hexdigest(),commit_sha256=hashlib.sha256(now).hexdigest(),
                positions=results,scope='Release card and pinned source both use the messages. Only the pinned code here also passes two data-loss strings to a second confirmation dialog.')

def check(project,blobs,z,edits,tests):
    if project=='pretix':
        tests['price_limits']=billing(blobs)
        tests['delete_event']=deletion(blobs)
        tests['webhook_labels']=webhook(blobs,z,edits)
    if project=='weblate':
        tests['repository_warnings']=warnings(blobs,z,edits)

