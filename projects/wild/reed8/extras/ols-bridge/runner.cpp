// CXXRTL pin bridge for a stock sigrok-cli OLS driver. Responses come only
// from the UART monitor in browser/driver.cpp. Command parsing below only
// schedules probe playback and determines how long to wait for output.
#include "driver.cpp"
#include <fstream>
#include <iomanip>
#include <iterator>
#include <sstream>
#include <vector>
namespace {
unsigned host_bytes=0, device_bytes=0, params_left=0, probe=0xfb, period=24;
bool stream_discovery=false;
unsigned emitted=0;
std::vector<unsigned char> source;
void ensure(bool ok,const std::string &why) {
    if(!ok) {
        std::cerr<<"FAIL at cycle "<<cycle_count()<<": "<<why<<"\n";
        std::exit(1);
    }
}
void ticks(unsigned n,unsigned rx=1,unsigned reset=0) {
    int e=advance(n,rx,probe,reset);
    if(e)ensure(false,"serial monitor or trap LED "+std::to_string(e));
}
void shift(unsigned b) {
    ticks(104,0);
    for(int j=0;j<8;++j)ticks(104,(b>>j)&1);
    ticks(104);
    ++host_bytes;
}
void receive_until_quiet() {
    unsigned deadline=cycle_count()+180000,last=cycle_count(),prior=rx_size();
    while(cycle_count()<deadline) {
        ticks(96);
        // The OLS driver checks for pending data after only 20 ms. Return
        // each decoded UART byte as soon as it arrives in simulated time.
        while(stream_discovery && emitted<rx_size()) {
            std::cout<<'+'<<std::hex<<std::setfill('0')<<std::setw(2)
                     <<unsigned(buffer[emitted++])<<std::endl;
        }
        if(rx_size()!=prior) { prior=rx_size(); last=cycle_count(); }
        if(prior && cycle_count()-last>2700)return;
    }
    ensure(false,"missing or unbounded identification response");
}
void acquire() {
    unsigned deadline=cycle_count()+600000;
    while(dut.p_led__g__n.get<bool>() && cycle_count()<deadline)ticks(1);
    ensure(!dut.p_led__g__n.get<bool>(),"busy LED did not light");
    // Before arm the idle probe level keeps D2 low. Drive the supplied
    // recording on the eight external pins one sample interval at a time.
    unsigned armed=cycle_count();
    for(auto octet:source) { probe=octet; ticks(period); }
    ticks(period+8);
    deadline=cycle_count()+300000+source.size()*2600;
    while(rx_size()<source.size() && cycle_count()<deadline)ticks(1024);
    ticks(4096);
    ensure(rx_size()==source.size(),"unexpected capture length");
    ensure(dut.p_led__g__n.get<bool>(),"busy LED still lit");
    probe=0xfb;
    std::cerr<<"armed="<<armed<<" end="<<cycle_count()
             <<" probes="<<source.size()<<" returned="<<rx_size()<<"\n";
}
unsigned nibble(char c) {
    if(c>='0' && c<='9')return c-'0';
    if(c>='a' && c<='f')return c-'a'+10;
    if(c>='A' && c<='F')return c-'A'+10;
    ensure(false,"invalid hex");
    return 0;
}
}
int main(int argc,char **argv) {
    ensure(argc>=2 && argc<=4,"Usage: ols-pins probes.bin [clocks-per-sample [--stream-discovery]]");
    std::ifstream f(argv[1],std::ios::binary);
    ensure(f.good(),"cannot open probe samples");
    source.assign(std::istreambuf_iterator<char>(f),std::istreambuf_iterator<char>());
    ensure(source.size()>=4 && source.size()<=65536 && source.size()%4==0,"invalid sample count");
    if(argc>=3)period=unsigned(std::strtoul(argv[2],nullptr,10));
    if(argc==4) {
        ensure(std::string(argv[3])=="--stream-discovery","unknown option");
        stream_discovery=true;
    }
    ensure(period>=1 && period<=65536 && period*uint64_t(source.size())<=120000000,"invalid duration");
    ticks(80,1,1); ticks(8192);
    ensure(!rx_size(),"unsolicited output before discovery");
    std::cout<<"READY"<<std::endl;
    std::string line;
    while(std::getline(std::cin,line)) {
        if(!line.empty() && line.back()=='\r')line.pop_back();
        ensure(line.size()%2==0 && line.size()<=4096,"invalid request length");
        for(size_t j=0;j<line.size();j+=2) {
            unsigned b=(nibble(line[j])<<4)|nibble(line[j+1]);
            shift(b);
            if(params_left){ --params_left; continue; }
            if(b&128)params_left=4;
            else if(b==0x02 || b==0x04)receive_until_quiet();
            else if(b==0x01)acquire();
        }
        std::ostringstream payload;
        payload<<std::hex<<std::setfill('0');
        // This buffer contains only bytes decoded from the observed UART TX pin.
        for(unsigned i=emitted;i<rx_size();++i)payload<<std::setw(2)<<unsigned(buffer[i]);
        device_bytes+=rx_size();
        emitted=0;
        consume();
        std::cout<<payload.str()<<std::endl;
    }
    std::cerr<<"clocks="<<cycle_count()<<" host_tx="<<host_bytes
             <<" device_tx="<<device_bytes<<"\n";
}
